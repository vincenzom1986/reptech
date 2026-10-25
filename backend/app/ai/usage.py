"""Registro dei consumi AI (F2): contesto della chiamata, prezzi per org, scrittura di `ai_usage`.

- `ai_context(...)` porta `feature`/`project_id`/`user_id` fino a `complete()` senza un kwarg
  su ogni Protocol. È una ContextVar: NON passa ai thread → i job a thread lo impostano dentro
  il worker.
- `record_usage` scrive in una sessione PROPRIA con commit indipendente: non committa né annulla
  la transazione del chiamante e non solleva mai (un errore del registro viene solo loggato).
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterator
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_ROME = ZoneInfo("Europe/Rome")
_SIX = Decimal("0.000001")
_MTOK = Decimal(1_000_000)

_CTX: ContextVar[dict | None] = ContextVar("ai_usage_context", default=None)


@contextmanager
def ai_context(feature: str, project_id: int | None = None, user_id: int | None = None) -> Iterator[None]:
    """Imposta il contesto delle chiamate AI fatte nel blocco (stesso thread)."""
    token = _CTX.set({"feature": feature, "project_id": project_id, "user_id": user_id})
    try:
        yield
    finally:
        _CTX.reset(token)


def current_context() -> dict | None:
    ctx = _CTX.get()
    return dict(ctx) if ctx is not None else None


def price_for(db: Session, org_id: int, model: str) -> tuple[float, float] | None:
    """(€/Mtok in ingresso, €/Mtok in uscita) dell'org per il modello; None se non compilato."""
    from app.models import AiModelPrice
    row = db.get(AiModelPrice, (org_id, model))
    if row is None:
        return None
    return float(row.input_eur_per_mtok), float(row.output_eur_per_mtok)


def _cost_decimal(tokens_in: int, tokens_out: int, price: tuple[float, float] | None) -> Decimal | None:
    if price is None:
        return None
    p_in, p_out = (Decimal(str(p)) for p in price)
    raw = (Decimal(int(tokens_in)) * p_in + Decimal(int(tokens_out)) * p_out) / _MTOK
    return raw.quantize(_SIX, rounding=ROUND_HALF_UP)


def cost_eur(tokens_in: int, tokens_out: int, price: tuple[float, float] | None) -> float | None:
    """Costo in euro (6 decimali); None se il modello non ha prezzo (mai 0 €)."""
    d = _cost_decimal(tokens_in, tokens_out, price)
    return float(d) if d is not None else None


def month_start_rome(now: datetime) -> datetime:
    """Inizio del mese di calendario a Roma, in UTC naive. `now` naive = UTC."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(_ROME)
    start = datetime(local.year, local.month, 1, tzinfo=_ROME)
    return start.astimezone(timezone.utc).replace(tzinfo=None)


def record_usage(bind, *, org_id: int, model: str, tokens_in: int, tokens_out: int,
                 estimated: bool, status: str, feature: str | None = None) -> None:
    """Scrive una riga di `ai_usage` in una sessione propria. Non solleva mai.

    `feature` esplicito vince sul contesto (serve a `key_test`); altrimenti dal contesto,
    altrimenti "unknown"."""
    ctx = _CTX.get() or {}
    try:
        from app.models import AiUsage
        with Session(bind=bind) as s:
            if bind.dialect.name == "postgresql":
                # mai bloccare la chiamata AI: se una FK attende un lock del chiamante si rinuncia
                s.execute(text("SET LOCAL lock_timeout = '5s'"))
            # una chiamata fallita non è fatturata dai provider: nessun costo
            cost = (_cost_decimal(tokens_in, tokens_out, price_for(s, org_id, model))
                    if status == "ok" else None)
            s.add(AiUsage(org_id=org_id, project_id=ctx.get("project_id"), user_id=ctx.get("user_id"),
                          feature=feature or ctx.get("feature") or "unknown", model=model,
                          tokens_in=int(tokens_in), tokens_out=int(tokens_out),
                          tokens_estimated=bool(estimated), cost_eur=cost, status=status))
            s.commit()
    except Exception:  # noqa: BLE001 — il registro non deve mai rompere la chiamata AI
        logger.warning("ai_usage: registrazione del consumo non riuscita (org %s, modello %s)",
                       org_id, model, exc_info=True)

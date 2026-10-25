"""Un solo controllo di policy per l'AI: chiamato da complete() (garanzia), da
resolve_default_model (pre-flight dei job) e, nei task successivi, da una dipendenza FastAPI."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.errors import AiCapReachedError, AiDisabledError
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.models.ai_settings import AiUsage, OrgAiSettings


def ai_enabled(db: Session, org_id: int) -> bool:
    """AI accesa per l'org? Riga assente = spenta (default per ogni org)."""
    row = db.get(OrgAiSettings, org_id)
    return bool(row is not None and row.ai_enabled)


def _month_start() -> datetime:
    from app.ai.usage import month_start_rome
    return month_start_rome(datetime.now(timezone.utc).replace(tzinfo=None))


def spent_month_eur(db: Session, org_id: int) -> float:
    """Spesa REALE del mese (Roma): somma di `cost_eur` NOT NULL delle sole chiamate riuscite.
    Le righe senza prezzo e quelle in errore (non fatturate) non contano."""
    total = (db.query(func.coalesce(func.sum(AiUsage.cost_eur), 0))
             .filter(AiUsage.org_id == org_id, AiUsage.status == "ok",
                     AiUsage.cost_eur.isnot(None), AiUsage.created_at >= _month_start())
             .scalar())
    return float(round(Decimal(str(total)), 6))


def unpriced_calls_month(db: Session, org_id: int) -> int:
    """Chiamate riuscite del mese senza prezzo: il tetto in euro non le vede."""
    return int(db.query(func.count(AiUsage.id))
               .filter(AiUsage.org_id == org_id, AiUsage.status == "ok",
                       AiUsage.cost_eur.is_(None), AiUsage.created_at >= _month_start())
               .scalar() or 0)


def cap_state(db: Session, org_id: int) -> dict:
    """Tetto, modalità, spesa del mese e superamento (cap NULL = nessun tetto)."""
    row = db.get(OrgAiSettings, org_id)
    cap = float(row.monthly_cap_eur) if row is not None and row.monthly_cap_eur is not None else None
    mode = row.cap_mode if row is not None and row.cap_mode else "warn"
    spent = spent_month_eur(db, org_id)
    exceeded = cap is not None and Decimal(str(spent)) >= Decimal(str(cap))
    return {"cap_eur": cap, "cap_mode": mode, "spent_month_eur": spent,
            "unpriced_calls_month": unpriced_calls_month(db, org_id), "cap_exceeded": exceeded}


def ensure_ai_allowed(db: Session | None, org_id: int | None, *, bypass_switch: bool = False) -> None:
    """Solleva AiDisabledError se l'AI non è permessa.

    - nessun contesto org (db o org_id assenti) → vietato sempre (le chiamate offline
      passano da `complete(..., offline=True)` e non arrivano qui);
    - AI spenta → vietato, salvo `bypass_switch` (prova di una chiave, che precede l'accensione).
    - tetto mensile superato in modalità «block» → AiCapReachedError (in «warn» passa)."""
    if db is None or org_id is None:
        raise AiDisabledError()
    if bypass_switch:
        return
    row = db.get(OrgAiSettings, org_id)
    if row is None or not row.ai_enabled:
        raise AiDisabledError()
    if row.monthly_cap_eur is not None and row.cap_mode == "block":
        spent = spent_month_eur(db, org_id)
        if Decimal(str(spent)) >= Decimal(str(row.monthly_cap_eur)):
            raise AiCapReachedError(spent, float(row.monthly_cap_eur))


def require_ai_enabled(ctx: AuthCtx = Depends(get_current_user), db: Session = Depends(get_db)) -> AuthCtx:
    """Dipendenza FastAPI degli endpoint AI: con l'AI spenta → 409 `ai_disabled` (handler globale)
    PRIMA di leggere le righe del progetto e di chiamare l'LLM."""
    ensure_ai_allowed(db, ctx.org_id)
    return ctx

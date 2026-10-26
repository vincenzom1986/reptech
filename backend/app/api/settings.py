from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai import key_check
from app.ai.key_check import PROVIDER_LABEL as _LABEL
from app.ai.models import PROVIDER_ENV
from app.api.deps import require_role, AuthCtx
from app.db import get_db
from app.ingest.ai.llm import complete
from app.models import ProviderKey
from app.security.crypto import decrypt, encrypt
from app.security.keys import resolve_api_key

router = APIRouter(prefix="/settings", tags=["settings"])

_TEST_MODEL = {
    "anthropic": "anthropic/claude-haiku-4-5-20251001",
    "openai": "openai/gpt-4o-mini",
    "openrouter": "openrouter/deepseek/deepseek-chat",
    "gemini": "gemini/gemini-2.5-flash",
}


class KeyIn(BaseModel):
    key: str


def _require_known(provider: str) -> None:
    if provider not in PROVIDER_ENV:
        raise HTTPException(status_code=422, detail=f"Provider sconosciuto: {provider}")


def _iso(dt: datetime | None) -> str | None:
    """ISO in UTC senza fuso (stessa forma su SQLite e Postgres)."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.isoformat()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_out(provider: str, kind: str, ok, code, at, credit=None) -> dict | None:
    if code is None:
        return None
    out = {"ok": bool(ok), "code": code, "message": key_check.message_for(code, provider, kind, credit),
           "at": _iso(at)}
    if kind == "auth":
        out["credit_usd"] = credit
    return out


def _org_rows(db: Session, org_id: int) -> dict[str, ProviderKey]:
    return {r.provider: r for r in db.query(ProviderKey).filter(ProviderKey.org_id == org_id).all()}


def _status(db: Session, provider: str, org_id: int, rows: dict | None = None,
            values: dict | None = None) -> dict:
    rows = _org_rows(db, org_id) if rows is None else rows
    # valori decifrati solo qui, per confronti lato server: mai restituiti
    values = {p: decrypt(r.encrypted_key) for p, r in rows.items()} if values is None else values
    row = rows.get(provider)
    value = values.get(provider)
    same = [] if value is None else [
        _LABEL[p] for p in PROVIDER_ENV if p != provider and values.get(p) is not None
        and values[p].strip() == value.strip()]
    return {
        "provider": provider,
        "label": _LABEL[provider],
        "configured": row is not None,
        "source": "db" if row is not None else None,
        "hint": ("…" + value[-4:]) if value else None,
        "updated_at": _iso(row.updated_at) if row is not None else None,
        "format_ok": key_check.format_ok(provider, value),
        "same_as": same,
        "auth": None if row is None else _check_out(provider, "auth", row.auth_ok, row.auth_code,
                                                    row.auth_at, row.auth_credit_usd),
        "request": None if row is None else _check_out(provider, "request", row.req_ok, row.req_code,
                                                       row.req_at),
    }


def _verify(db: Session, row: ProviderKey) -> None:
    """Verifica gratuita (elenco modelli) e salvataggio dell'esito. Non solleva mai."""
    res = key_check.check_key(row.provider, decrypt(row.encrypted_key))
    row.auth_ok = res["code"] == "ok"
    row.auth_code = res["code"]
    row.auth_credit_usd = res["credit_usd"]
    row.auth_at = _now()
    db.commit()


@router.get("/llm-keys")
def list_llm_keys(db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(require_role("admin"))) -> list[dict]:
    rows = _org_rows(db, ctx.org_id)
    values = {p: decrypt(r.encrypted_key) for p, r in rows.items()}
    return [_status(db, p, ctx.org_id, rows, values) for p in PROVIDER_ENV]


@router.put("/llm-keys/{provider}")
def set_llm_key(provider: str, body: KeyIn, db: Session = Depends(get_db),
                ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    _require_known(provider)
    key = body.key.strip()
    if not key:
        raise HTTPException(status_code=422, detail="Chiave vuota.")
    row = db.query(ProviderKey).filter(
        ProviderKey.org_id == ctx.org_id, ProviderKey.provider == provider
    ).first()
    if row is not None:
        row.encrypted_key = encrypt(key)
    else:
        row = ProviderKey(org_id=ctx.org_id, provider=provider, encrypted_key=encrypt(key))
        db.add(row)
    # chiave nuova: gli esiti della chiave precedente non valgono più
    row.auth_ok = row.auth_code = row.auth_at = row.auth_credit_usd = None
    row.req_ok = row.req_code = row.req_at = None
    db.commit()
    from app.security import audit
    audit.record(db, "config.provider_key", user=ctx.user, detail={"provider": provider, "action": "set"})
    _verify(db, row)  # best-effort: rete giù = auth.code "network", il salvataggio resta
    return _status(db, provider, ctx.org_id)


@router.post("/llm-keys/{provider}/verify")
def verify_llm_key(provider: str, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Verifica gratuita della chiave salvata: nessun token speso, nessuna generazione."""
    _require_known(provider)
    row = db.get(ProviderKey, (ctx.org_id, provider))
    if row is None:
        raise HTTPException(status_code=422, detail="Nessuna chiave configurata per questo provider.")
    _verify(db, row)
    return _status(db, provider, ctx.org_id)


@router.delete("/llm-keys/{provider}", status_code=204)
def delete_llm_key(provider: str, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(require_role("admin"))) -> None:
    _require_known(provider)
    row = db.query(ProviderKey).filter(
        ProviderKey.org_id == ctx.org_id, ProviderKey.provider == provider
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Nessuna chiave in-app per questo provider.")
    db.delete(row)
    db.commit()
    from app.security import audit
    audit.record(db, "config.provider_key", user=ctx.user, detail={"provider": provider, "action": "delete"})
    # l'AI funziona solo con le chiavi dell'org: tolta l'ultima, si spegne
    from app.ai.policy import ai_enabled
    from app.models import OrgAiSettings
    from app.security.keys import configured_providers
    if ai_enabled(db, ctx.org_id) and not configured_providers(db, ctx.org_id):
        db.get(OrgAiSettings, ctx.org_id).ai_enabled = False
        db.commit()
        audit.record(db, "ai.settings", user=ctx.user, detail={"enabled": False, "reason": "last_key_deleted"})


@router.post("/llm-keys/{provider}/test")
def test_llm_key(provider: str, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Prova di una richiesta vera (costo minimo) al modello di prova del provider."""
    _require_known(provider)
    key = resolve_api_key(provider, db, ctx.org_id)
    if key is None:
        raise HTTPException(status_code=422, detail="Nessuna chiave configurata per questo provider.")
    try:
        complete([{"role": "user", "content": "ping"}], model=_TEST_MODEL[provider],
                 db=db, org_id=ctx.org_id, timeout=15.0, bypass_switch=True)
        code = "ok"
    except Exception as exc:  # noqa: BLE001 — si classifica, il testo del provider non esce mai
        code = key_check.classify(exc=exc)
    row = db.get(ProviderKey, (ctx.org_id, provider))
    at = _now()
    if row is not None:
        row.req_ok, row.req_code, row.req_at = code == "ok", code, at
        db.commit()
    return {"ok": code == "ok", "code": code, "message": key_check.message_for(code, provider, "request"),
            "at": _iso(at)}

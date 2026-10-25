from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.models import PROVIDER_ENV
from app.api.deps import require_role, AuthCtx
from app.db import get_db
from app.ingest.ai.llm import complete
from app.models import ProviderKey
from app.security.crypto import decrypt, encrypt
from app.security.keys import resolve_api_key

router = APIRouter(prefix="/settings", tags=["settings"])

_LABEL = {
    "anthropic": "Anthropic (Claude)",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
    "gemini": "Google Gemini",
}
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


def _status(db: Session, provider: str, org_id: int) -> dict:
    row = db.query(ProviderKey).filter(
        ProviderKey.org_id == org_id, ProviderKey.provider == provider
    ).first()
    if row is not None:
        value, source = decrypt(row.encrypted_key), "db"
        dt = row.updated_at
        if dt is not None and dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        updated = dt.isoformat() if dt is not None else None
    else:
        value, source, updated = None, None, None
    return {
        "provider": provider,
        "label": _LABEL[provider],
        "configured": value is not None,
        "source": source,
        "hint": ("…" + value[-4:]) if value else None,
        "updated_at": updated,
    }


@router.get("/llm-keys")
def list_llm_keys(db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(require_role("admin"))) -> list[dict]:
    return [_status(db, p, ctx.org_id) for p in PROVIDER_ENV]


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
        db.add(ProviderKey(org_id=ctx.org_id, provider=provider, encrypted_key=encrypt(key)))
    db.commit()
    from app.security import audit
    audit.record(db, "config.provider_key", user=ctx.user, detail={"provider": provider, "action": "set"})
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
    _require_known(provider)
    key = resolve_api_key(provider, db, ctx.org_id)
    if key is None:
        raise HTTPException(status_code=422, detail="Nessuna chiave configurata per questo provider.")
    try:
        complete([{"role": "user", "content": "ping"}], model=_TEST_MODEL[provider],
                 db=db, org_id=ctx.org_id, timeout=15.0, bypass_switch=True)
        return {"ok": True}
    except Exception as exc:  # noqa: BLE001 — riportiamo l'errore in modo leggibile
        return {"ok": False, "error": str(exc).replace(key, "***")[:200]}  # a provider may echo the key back

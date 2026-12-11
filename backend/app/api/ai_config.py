"""Impostazioni › Intelligenza artificiale (solo amministratori): deployment Foundry dichiarati, prova di un
deployment, profili di configurazione. Le impostazioni correnti restano su /rdi/settings."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx, require_role
from app.db import get_db
from app.reptech import ai_config as A
from app.reptech import rdi_jobs as J
from app.security import audit

router = APIRouter(prefix="/ai-config", tags=["ai-config"])
ADMIN = require_role("admin")


def _user(ctx: AuthCtx) -> str | None:
    return getattr(ctx.user, "email", None)


@router.get("")
def get_config(db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    return {**A.get_config(db, ctx.org_id), "kinds": list(A.KINDS), "residency": A.RESIDENCY_LABEL}


class DeploymentsIn(BaseModel):
    deployments: list[dict]


@router.put("/deployments")
def put_deployments(body: DeploymentsIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    try:
        out = A.save_deployments(db, ctx.org_id, body.deployments, _user(ctx))
    except A.AiConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit.record(db, "config.ai_deployments", org_id=ctx.org_id, user=ctx.user,
                 detail={"deployments": [f"{d['name']}:{d['kind']}:{d['residency']}" for d in out]})
    return {"deployments": out}


class DeploymentTestIn(BaseModel):
    name: str
    kind: str = "llm"


@router.post("/deployments/test")
def test_deployment(body: DeploymentTestIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    """Una chiamata minima al deployment con endpoint e chiave dell'organizzazione: raggiungibilità e latenza.
    Senza temperatura né livello di ragionamento, così funziona con ogni famiglia di modelli."""
    from app.security.keys import resolve_api_key
    values = J.get_settings(db, ctx.org_id)
    base = values.get("azure_api_base") or None
    version = (values.get("azure_api_version") or J.AZURE_DEFAULT_API_VERSION) if base else None
    key = resolve_api_key("azure", db, ctx.org_id)
    if not key:
        return {"ok": False, "error": "Nessuna chiave Azure: inseriscila nella scheda Connessioni"}
    name = body.name.strip()
    t0 = time.perf_counter()
    try:
        if body.kind == "embedding":
            import litellm                                       # niente numpy: l'immagine dell'api non lo ha
            r = litellm.embedding(model=f"azure/{name}", input=["prova"], timeout=60.0, api_key=key,
                                  **{k: v for k, v in {"api_base": base, "api_version": version}.items() if v})
            dim = len(r.data[0]["embedding"])
            reply = f"vettori di {dim} dimensioni"
        else:
            from app.ingest.ai.llm import complete
            reply = complete([{"role": "user", "content": "Rispondi solo con la parola: pronto"}],
                             model=f"azure/{name}", timeout=60.0, api_key=key, api_base=base,
                             api_version=version)[:80]
    except Exception as exc:                                     # noqa: BLE001 — il messaggio serve all'utente
        return {"ok": False, "error": str(exc)[:400].replace(key, "***"),
                "latency_ms": int((time.perf_counter() - t0) * 1000)}
    return {"ok": True, "reply": reply, "latency_ms": int((time.perf_counter() - t0) * 1000)}


class ProfileIn(BaseModel):
    name: str
    values: dict
    description: str | None = None
    original_name: str | None = None


@router.put("/profiles")
def put_profile(body: ProfileIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    try:
        prof = A.save_profile(db, ctx.org_id, body.name, body.values, body.description, _user(ctx),
                              original_name=body.original_name)
    except (A.AiConfigError, J.SettingsError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit.record(db, "config.ai_profile", org_id=ctx.org_id, user=ctx.user,
                 detail={"action": "save", "profile": prof["name"]})
    return {"profile": prof}


@router.delete("/profiles/{name:path}", status_code=204)
def delete_profile(name: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> None:
    try:
        A.delete_profile(db, ctx.org_id, name, _user(ctx))
    except A.AiConfigError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except LookupError:
        raise HTTPException(status_code=404, detail="Profilo non trovato") from None
    audit.record(db, "config.ai_profile", org_id=ctx.org_id, user=ctx.user,
                 detail={"action": "delete", "profile": name})


@router.post("/profiles/{name:path}/activate")
def activate_profile(name: str, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    try:
        values = A.activate_profile(db, ctx.org_id, name, _user(ctx))
    except LookupError:
        raise HTTPException(status_code=404, detail="Profilo non trovato") from None
    except J.SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    audit.record(db, "config.ai_profile", org_id=ctx.org_id, user=ctx.user,
                 detail={"action": "activate", "profile": name})
    return {"values": values, "active_profile": name}

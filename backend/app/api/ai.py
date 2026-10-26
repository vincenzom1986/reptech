"""Stato e interruttore dell'AI per l'organizzazione."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.ai.policy import ai_enabled, cap_state, require_ai_enabled
from app.api.deps import AuthCtx, get_current_user, require_role
from app.db import get_db
from app.ai.key_check import DEFINITIVE
from app.ai.models import CURATED_MODELS
from app.models import AiModelPrice, AiUsage, OrgAiSettings
from app.security import audit
from app.security.keys import configured_providers

router = APIRouter(prefix="/ai", tags=["ai"])
project_router = APIRouter(tags=["ai"])


class AiSettingsIn(BaseModel):
    ai_enabled: bool | None = None
    # tetto e modalità: SOLO il proprietario (campo assente = invariato; null = nessun tetto)
    monthly_cap_eur: float | None = Field(default=None, ge=0, le=100_000_000)
    cap_mode: Literal["warn", "block"] | None = None


def ai_status(db: Session, ctx: AuthCtx) -> dict:
    from app.models import ProviderKey
    from app.security.keys import last_check

    provs = sorted(configured_providers(db, ctx.org_id))
    keys = db.query(ProviderKey).filter(ProviderKey.org_id == ctx.org_id).all()
    checks = [last_check(r) for r in keys]
    return {
        # ultimo esito (verifica o prova) = chiave rifiutata o senza permessi
        "keys_problem": any(ok is False and code in DEFINITIVE for ok, code in checks),
        "keys_verified": sum(1 for r in keys if r.auth_ok is True),
        "enabled": ai_enabled(db, ctx.org_id),
        "has_provider": bool(provs),
        "providers": provs,
        "can_manage": ctx.role in ("admin", "owner"),
        **cap_state(db, ctx.org_id),
    }


@router.get("/status")
def get_status(db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    return ai_status(db, ctx)


@router.put("/settings")
def put_settings(request: Request, body: AiSettingsIn, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    sent = body.model_fields_set
    if not sent & {"ai_enabled", "monthly_cap_eur", "cap_mode"}:
        raise HTTPException(status_code=422, detail="Nessuna impostazione da modificare.")
    cap_fields = sent & {"monthly_cap_eur", "cap_mode"}
    if cap_fields and ctx.role != "owner":
        audit.record(db, "access.denied", outcome="fail", user=ctx.user,
                     detail={"method": request.method, "path": request.url.path, "role": ctx.role})
        raise HTTPException(status_code=403, detail="Operazione non consentita per il tuo ruolo")
    if body.ai_enabled and not configured_providers(db, ctx.org_id):
        raise HTTPException(status_code=422, detail="Per accendere l'AI salva prima almeno una chiave.")
    if "cap_mode" in sent and body.cap_mode is None:
        raise HTTPException(status_code=422, detail="Modalità del tetto non valida.")
    row = db.get(OrgAiSettings, ctx.org_id)
    if row is None:
        row = OrgAiSettings(org_id=ctx.org_id, ai_enabled=False, cap_mode="warn")
        db.add(row)
    detail: dict = {}
    if "ai_enabled" in sent and body.ai_enabled is not None:
        row.ai_enabled = body.ai_enabled
        detail["enabled"] = body.ai_enabled
    if "monthly_cap_eur" in sent:
        row.monthly_cap_eur = (None if body.monthly_cap_eur is None else
                               Decimal(str(body.monthly_cap_eur)).quantize(Decimal("0.01"), ROUND_HALF_UP))
        detail["cap_eur"] = body.monthly_cap_eur
    if "cap_mode" in sent:
        row.cap_mode = body.cap_mode
        detail["cap_mode"] = body.cap_mode
    row.updated_by = ctx.user.id
    db.commit()
    audit.record(db, "ai.settings", user=ctx.user, detail=detail)
    return ai_status(db, ctx)


class EstimateIn(BaseModel):
    feature: str
    model: str | None = None
    params: dict = Field(default_factory=dict)


@project_router.post("/projects/{project_id}/ai/estimate")
def estimate(project_id: int, body: EstimateIn, request: Request, db: Session = Depends(get_db),
             ctx: AuthCtx = Depends(require_ai_enabled)) -> dict:
    """Stima di un'azione AI PRIMA di eseguirla: chiamate, token, costo (prezzi dell'org) e tetto.
    Usa gli stessi pianificatori dell'azione vera (`app/ai/estimate.py`); NESSUNA chiamata LLM."""
    from app.ai.errors import AiUnavailableError
    from app.ai.estimate import ADMIN_FEATURES, ESTIMATORS
    from app.ai.models import resolve_default_model
    from app.ai.usage import cost_eur, price_for
    from app.api.analytics import _require_project

    estimator = ESTIMATORS.get(body.feature)
    if estimator is None:
        raise HTTPException(status_code=422, detail=f"Funzione AI sconosciuta: {body.feature}")
    if body.feature in ADMIN_FEATURES:
        require_role("admin")(request, ctx, db)          # stesso 403 (e audit) dell'azione vera
    project = _require_project(db, project_id, ctx)      # 404 cross-org
    params = dict(body.params or {})
    if body.model is not None:
        params.setdefault("model", body.model)
    plan = estimator(db, project, ctx, params)
    model = plan.model
    if model is None:
        try:
            model = resolve_default_model(db, ctx.org_id)
        except AiUnavailableError:
            if plan.calls:
                raise
    tokens_in, tokens_out = plan.tokens_in, plan.tokens_out_max
    price = price_for(db, ctx.org_id, model) if model else None
    cost = cost_eur(tokens_in, tokens_out, price)
    cap = cap_state(db, ctx.org_id)
    cap_eur, spent = cap["cap_eur"], cap["spent_month_eur"]
    warning = cap_eur is not None and (
        Decimal(str(spent)) >= Decimal(str(cap_eur))
        or (cost is not None and Decimal(str(spent)) + Decimal(str(cost)) > Decimal(str(cap_eur))))
    return {"feature": body.feature, "model": model, "calls": plan.calls,
            "tokens_in": tokens_in, "tokens_out_max": tokens_out,
            "cost_eur": cost, "priced": price is not None, "approx": plan.approx,
            "cap_warning": bool(warning), "spent_month_eur": spent, "cap_eur": cap_eur}


# ---------------------------------------------------------------- consumi e prezzi

_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_SIX = Decimal("0.000001")


def _num(v) -> float | None:
    """Numeric/Decimal -> float a 6 decimali (nessun rumore di virgola mobile)."""
    if v is None:
        return None
    return float(Decimal(str(v)).quantize(_SIX, rounding=ROUND_HALF_UP))


def _month_bounds(month: str | None) -> tuple[str, datetime, datetime]:
    """(YYYY-MM, inizio, fine) del mese di calendario a Roma, in UTC naive. Fine = inizio del mese dopo."""
    from app.ai.usage import month_start_rome
    if month is None:
        # `month_start_rome` è l'inizio del mese a Roma espresso in UTC (cade a fine mese precedente):
        # +15 giorni ricade a metà del mese giusto, da cui si leggono anno e mese senza ambiguità
        mid = month_start_rome(datetime.now(timezone.utc).replace(tzinfo=None)) + timedelta(days=15)
        y, m = mid.year, mid.month
    else:
        match = _MONTH_RE.match(month)
        if not match:
            raise HTTPException(status_code=422, detail="Mese non valido: usa il formato AAAA-MM.")
        y, m = int(match.group(1)), int(match.group(2))
        if not 2000 <= y <= 2100:
            raise HTTPException(status_code=422, detail="Mese non valido: usa il formato AAAA-MM.")
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)

    def at(yy: int, mm: int) -> datetime:
        return datetime(yy, mm, 1, tzinfo=ZoneInfo("Europe/Rome")).astimezone(timezone.utc).replace(tzinfo=None)

    try:
        return f"{y:04d}-{m:02d}", at(y, m), at(ny, nm)
    except (ValueError, OverflowError):
        raise HTTPException(status_code=422, detail="Mese non valido: usa il formato AAAA-MM.")


def _group(db: Session, org_id: int, start: datetime, end: datetime, col) -> list[dict]:
    rows = (db.query(col, func.count(AiUsage.id), func.coalesce(func.sum(AiUsage.tokens_in), 0),
                     func.coalesce(func.sum(AiUsage.tokens_out), 0),
                     func.sum(case((AiUsage.status == "ok", AiUsage.cost_eur), else_=None)))
            .filter(AiUsage.org_id == org_id, AiUsage.created_at >= start, AiUsage.created_at < end)
            .group_by(col).order_by(col).all())
    name = "feature" if col is AiUsage.feature else "model"
    return [{name: k, "calls": int(n), "tokens_in": int(ti), "tokens_out": int(to), "cost_eur": _num(c)}
            for k, n, ti, to, c in rows]


@router.get("/usage/summary")
def usage_summary(month: str | None = None, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    label, start, end = _month_bounds(month)
    flt = (AiUsage.org_id == ctx.org_id, AiUsage.created_at >= start, AiUsage.created_at < end)
    calls, tin, tout = db.query(func.count(AiUsage.id), func.coalesce(func.sum(AiUsage.tokens_in), 0),
                                func.coalesce(func.sum(AiUsage.tokens_out), 0)).filter(*flt).one()
    total = db.query(func.coalesce(func.sum(AiUsage.cost_eur), 0)).filter(
        *flt, AiUsage.status == "ok", AiUsage.cost_eur.isnot(None)).scalar()
    unpriced = db.query(func.count(AiUsage.id)).filter(
        *flt, AiUsage.status == "ok", AiUsage.cost_eur.is_(None)).scalar()
    recent = (db.query(AiUsage).filter(*flt).order_by(AiUsage.created_at.desc(), AiUsage.id.desc())
              .limit(20).all())
    cap = cap_state(db, ctx.org_id)
    return {
        "month": label, "total_eur": _num(total) or 0.0,
        "tokens_in": int(tin), "tokens_out": int(tout), "calls": int(calls),
        "unpriced_calls": int(unpriced or 0),
        "by_feature": _group(db, ctx.org_id, start, end, AiUsage.feature),
        "by_model": _group(db, ctx.org_id, start, end, AiUsage.model),
        "recent": [{"created_at": r.created_at.isoformat(), "feature": r.feature, "model": r.model,
                    "project_id": r.project_id, "tokens_in": r.tokens_in, "tokens_out": r.tokens_out,
                    "cost_eur": _num(r.cost_eur) if r.status == "ok" else None, "status": r.status}
                   for r in recent],
        "cap_eur": cap["cap_eur"], "cap_mode": cap["cap_mode"],
    }


class PriceIn(BaseModel):
    input_eur_per_mtok: float = Field(ge=0, le=1000, allow_inf_nan=False)
    output_eur_per_mtok: float = Field(ge=0, le=1000, allow_inf_nan=False)


def _check_model(model: str) -> str:
    if not model.strip() or len(model) > 200:
        raise HTTPException(status_code=422, detail="Identificativo del modello non valido (1-200 caratteri).")
    return model


def _price_out(model: str, row: AiModelPrice | None) -> dict:
    if row is None:
        return {"model": model, "input_eur_per_mtok": None, "output_eur_per_mtok": None, "updated_at": None}
    ts = row.updated_at
    if ts is not None and ts.tzinfo is not None:
        ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    return {"model": model, "input_eur_per_mtok": float(row.input_eur_per_mtok),
            "output_eur_per_mtok": float(row.output_eur_per_mtok),
            "updated_at": ts.isoformat() if ts else None}


def _with_list_price(row: dict, catalog_ready: bool = True) -> dict:
    from app.ingest.ai.llm import list_price_usd_per_mtok
    lp = list_price_usd_per_mtok(row["model"]) if catalog_ready else None
    return {**row, "list_input_usd_per_mtok": lp[0] if lp else None,
            "list_output_usd_per_mtok": lp[1] if lp else None, "list_source": "litellm" if lp else None,
            "list_pending": not catalog_ready}


@router.get("/prices")
def list_prices(db: Session = Depends(get_db), ctx: AuthCtx = Depends(require_role("admin"))) -> list[dict]:
    """Curati per primi, poi i modelli usati dall'org negli ultimi 90 giorni e quelli con un prezzo salvato.
    Il listino (`list_*`, USD) è solo indicativo: il costo usa sempre i prezzi in EUR dell'org."""
    rows = {r.model: r for r in db.query(AiModelPrice).filter(AiModelPrice.org_id == ctx.org_id).all()}
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=90)
    used = {m for (m,) in db.query(AiUsage.model).filter(AiUsage.org_id == ctx.org_id,
                                                        AiUsage.created_at >= since).distinct()}
    models = [c["id"] for c in CURATED_MODELS]
    models += sorted((used | set(rows)) - set(models))
    from app.ingest.ai.llm import preload_price_catalog, price_catalog_ready
    ready = price_catalog_ready()
    if not ready:
        preload_price_catalog()      # il primo caricamento dura ~20 s: non si aspetta qui
    return [_with_list_price(_price_out(m, rows.get(m)), ready) for m in models]


@router.put("/prices/{model:path}")
def put_price(model: str, body: PriceIn, db: Session = Depends(get_db),
              ctx: AuthCtx = Depends(require_role("owner"))) -> dict:
    _check_model(model)
    row = db.get(AiModelPrice, (ctx.org_id, model))
    if row is None:
        row = AiModelPrice(org_id=ctx.org_id, model=model)
        db.add(row)
    row.input_eur_per_mtok = Decimal(str(body.input_eur_per_mtok))
    row.output_eur_per_mtok = Decimal(str(body.output_eur_per_mtok))
    row.updated_by = ctx.user.id
    db.commit()
    db.refresh(row)
    audit.record(db, "ai.prices", user=ctx.user,
                 detail={"action": "set", "model": model, "input_eur_per_mtok": body.input_eur_per_mtok,
                         "output_eur_per_mtok": body.output_eur_per_mtok})
    return _price_out(model, row)


@router.delete("/prices/{model:path}", status_code=204)
def delete_price(model: str, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("owner"))) -> Response:
    _check_model(model)
    row = db.get(AiModelPrice, (ctx.org_id, model))
    if row is not None:
        db.delete(row)
        db.commit()
        audit.record(db, "ai.prices", user=ctx.user, detail={"action": "delete", "model": model})
    return Response(status_code=204)

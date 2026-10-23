"""Conservazione, estrazione e cancellazione dei dati (RNF-PRIV-OBB-004).

- `GET  …/retention`            politica del progetto (tutti gli utenti del progetto)
- `PUT  …/retention`            modifica (solo RepTech Supervisor), evento `data.retention_policy`
- `GET  …/retention/preview`    contenuti che la politica (salvata o in modifica) cancellerebbe adesso
- `GET  …/retention/matching`   quanti contenuti corrispondono ai filtri (Supervisor)
- `GET  …/retention/export.csv` estrazione su richiesta, CSV in streaming (Supervisor), `data.export`
- `POST …/retention/delete`     cancellazione su richiesta con conferma esplicita (Supervisor), `data.delete`
"""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AuthCtx, get_current_user, require_role
from app.api.reptech import _reptech_project
from app.db import get_db
from app.models import Mention, RetentionPolicy
from app.reptech import retention as rt
from app.security import audit

router = APIRouter(prefix="/projects/{project_id}/reptech/retention", tags=["reptech"])
SUPERVISOR = require_role("admin")


def _who(ctx: AuthCtx) -> str | None:
    return (ctx.user.name or ctx.user.email) if ctx.user else None


def _policy_out(p: RetentionPolicy | None, ctx: AuthCtx) -> dict:
    return {"social_months": p.social_months if p else None, "news_months": p.news_months if p else None,
            "updated_by": p.updated_by if p else None, "updated_at": rt._iso(p.updated_at) if p else None,
            "last_run_at": rt._iso(p.last_run_at) if p else None,
            "last_run_result": p.last_run_result if p else None,
            "min_months": rt.MIN_MONTHS, "max_months": rt.MAX_MONTHS,
            "editable": ctx.role in ("admin", "owner")}


def _get_policy(db: Session, project_id: int) -> RetentionPolicy | None:
    return db.query(RetentionPolicy).filter(RetentionPolicy.project_id == project_id).first()


def _months(field: str, value) -> int | None:
    try:
        return rt.validate_months(field, value)
    except rt.RetentionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("")
def get_policy(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _reptech_project(db, project_id, ctx)
    return _policy_out(_get_policy(db, project_id), ctx)


class PolicyIn(BaseModel):
    # Any: la validazione (intero 1–120 o vuoto) è fatta da `validate_months` con un messaggio italiano
    social_months: Any = None
    news_months: Any = None


@router.put("")
def update_policy(project_id: int, body: PolicyIn, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    _reptech_project(db, project_id, ctx)
    social = _months("social_months", body.social_months)
    news = _months("news_months", body.news_months)
    p = _get_policy(db, project_id)
    before = {"social_months": p.social_months, "news_months": p.news_months} if p else \
        {"social_months": None, "news_months": None}
    if p is None:
        p = RetentionPolicy(project_id=project_id)
        db.add(p)
    p.social_months, p.news_months, p.updated_by = social, news, _who(ctx)
    p.last_run_at = None               # nuova politica: il job la applica al prossimo controllo
    db.commit()
    db.refresh(p)
    audit.record(db, "data.retention_policy", user=ctx.user,
                 detail={"project_id": project_id, "social_months": social, "news_months": news, "before": before})
    return _policy_out(p, ctx)


@router.get("/preview")
def preview_policy(project_id: int, social_months: str | None = Query(None), news_months: str | None = Query(None),
                   db: Session = Depends(get_db), ctx: AuthCtx = Depends(get_current_user)) -> dict:
    """Senza parametri: la politica salvata. Con i parametri (anche vuoti): i valori in modifica."""
    _reptech_project(db, project_id, ctx)
    p = _get_policy(db, project_id)
    social = _months("social_months", social_months) if social_months is not None else (p.social_months if p else None)
    news = _months("news_months", news_months) if news_months is not None else (p.news_months if p else None)
    return rt.preview(db, project_id, social, news)


def filters_dep(kind: str = Query("all"), date_from: date | None = Query(None), date_to: date | None = Query(None),
                entity: str | None = Query(None)) -> rt.ContentFilter:
    return _checked(rt.ContentFilter(kind=kind, date_from=date_from, date_to=date_to,
                                     entity=(entity or "").strip() or None))


def _checked(f: rt.ContentFilter) -> rt.ContentFilter:
    try:
        f.validate()
    except rt.RetentionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return f


@router.get("/matching")
def matching(project_id: int, f: rt.ContentFilter = Depends(filters_dep), db: Session = Depends(get_db),
             ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    _reptech_project(db, project_id, ctx)
    return {**rt.matching(db, project_id, f), "filters": f.as_dict()}


@router.get("/export.csv")
def export_csv(project_id: int, f: rt.ContentFilter = Depends(filters_dep), db: Session = Depends(get_db),
               ctx: AuthCtx = Depends(SUPERVISOR)) -> StreamingResponse:
    _reptech_project(db, project_id, ctx)
    from app.reptech.analytics import entity_meta
    ids = [i for (i,) in rt.filter_query(db, project_id, f).order_by(Mention.id)]
    counts = rt.matching(db, project_id, f)
    audit.record(db, "data.export", user=ctx.user,
                 detail={"project_id": project_id, **f.as_dict(), "rows": len(ids),
                         "social": counts["social"], "news": counts["news"]})
    meta = entity_meta(db, project_id)
    name = f"contenuti-progetto-{project_id}.csv"
    return StreamingResponse(rt.csv_stream(rt.export_rows(db, project_id, ids, meta)),
                             media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{name}"',
                                      "X-Total-Count": str(len(ids))})


class DeleteIn(BaseModel):
    kind: str = "all"
    date_from: date | None = None
    date_to: date | None = None
    entity: str | None = None
    confirm: bool = False
    # facoltativo: il numero mostrato nella finestra di conferma; se nel frattempo i dati sono
    # cambiati la cancellazione si ferma (409) e l'utente rivede il conteggio
    expected_total: int | None = None


@router.post("/delete")
def delete_on_request(project_id: int, body: DeleteIn, db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(SUPERVISOR)) -> dict:
    project = _reptech_project(db, project_id, ctx)
    f = _checked(rt.ContentFilter(kind=body.kind, date_from=body.date_from, date_to=body.date_to,
                                  entity=(body.entity or "").strip() or None))
    if body.confirm is not True:
        raise HTTPException(status_code=422, detail="Cancellazione non confermata: la conferma esplicita è obbligatoria.")
    ids = [i for (i,) in rt.filter_query(db, project_id, f).order_by(Mention.id)]
    if body.expected_total is not None and body.expected_total != len(ids):
        raise HTTPException(status_code=409, detail=(
            f"I contenuti corrispondenti ai filtri sono cambiati ({len(ids)} invece di {body.expected_total}): "
            "ricontrollare prima di cancellare."))
    try:
        res = rt.delete_matching(db, project, ids, rt.matching(db, project_id, f))
    except rt.ProjectBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    audit.record(db, "data.delete", user=ctx.user,
                 detail={"project_id": project_id, "trigger": "richiesta", **f.as_dict(),
                         "social": res["social"], "news": res["news"], "rows": res["rows"]})
    return {"social": res["social"], "news": res["news"], "total": res["total"], "rows": res["rows"]}

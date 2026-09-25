"""API fonti automatiche (`/projects/{id}/sources`): solo admin/owner (Supervisor per RepTech)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import AuthCtx, require_role
from app.db import get_db
from app.ingest.sources import SOURCES, get_source
from app.ingest.sources.base import ConfigError
from app.ingest.sources.runner import MIN_INTERVAL, run_source
from app.models import DataSource

router = APIRouter(prefix="/projects/{project_id}/sources", tags=["sources"])
ADMIN = require_role("admin")


def _out(s: DataSource) -> dict:
    def iso(d):
        return d.replace(tzinfo=None).isoformat() if d else None
    return {"id": s.id, "kind": s.kind, "name": s.name, "config": s.config or {}, "interval_minutes": s.interval_minutes,
            "enabled": s.enabled, "created_by": s.created_by, "created_at": iso(s.created_at),
            "last_run_at": iso(s.last_run_at), "last_status": s.last_status, "last_fetched": s.last_fetched,
            "last_new": s.last_new, "last_error": s.last_error, "total_new": s.total_new}


def _get(db: Session, project_id: int, source_id: int) -> DataSource:
    s = db.get(DataSource, source_id)
    if s is None or s.project_id != project_id:
        raise HTTPException(status_code=404, detail="Fonte non trovata")
    return s


def _validate(kind: str, config: dict) -> dict:
    try:
        return get_source(kind).validate(config)
    except ConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class SourceIn(BaseModel):
    kind: str
    name: str = Field(..., min_length=1, max_length=120)
    config: dict = Field(default_factory=dict)
    interval_minutes: int = Field(60, ge=MIN_INTERVAL, le=7 * 24 * 60)
    enabled: bool = True


class SourcePatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    config: dict | None = None
    interval_minutes: int | None = Field(None, ge=MIN_INTERVAL, le=7 * 24 * 60)
    enabled: bool | None = None


@router.get("/kinds")
def source_kinds(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> list[dict]:
    _require_project(db, project_id, ctx)
    get_source("rss")                                   # registra i connettori
    return [{"kind": k, "label": s.label} for k, s in SOURCES.items()]


@router.get("")
def list_sources(project_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> list[dict]:
    _require_project(db, project_id, ctx)
    return [_out(s) for s in db.query(DataSource).filter(DataSource.project_id == project_id).order_by(DataSource.id)]


def _enforce(db: Session, project_id: int, config: dict | None, interval: int | None) -> None:
    """Controlli configurati dal Supervisor sui campi della fonte (RNF-ACC-OBB-005)."""
    from app.reptech.field_rules import enforce
    vals = {}
    if config and config.get("url"):
        vals["fonti.url"] = config["url"]
    if interval is not None:
        vals["fonti.intervallo_minuti"] = interval
    if vals:
        enforce(db, project_id, vals)


@router.post("", status_code=201)
def create_source(project_id: int, body: SourceIn, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    _require_project(db, project_id, ctx)
    _enforce(db, project_id, body.config, body.interval_minutes)
    cfg = _validate(body.kind, body.config)
    user = ctx.user
    s = DataSource(project_id=project_id, kind=body.kind, name=body.name.strip(), config=cfg,
                   interval_minutes=body.interval_minutes, enabled=body.enabled,
                   created_by=(user.name or user.email) if user else None)
    db.add(s)
    db.commit()
    from app.security import audit
    audit.record(db, "config.source", user=ctx.user, detail={"project_id": project_id, "source_id": s.id,
                                                              "kind": s.kind, "action": "create"})
    return _out(s)


@router.patch("/{source_id}")
def update_source(project_id: int, source_id: int, body: SourcePatch, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(ADMIN)) -> dict:
    _require_project(db, project_id, ctx)
    s = _get(db, project_id, source_id)
    _enforce(db, project_id, body.config, body.interval_minutes)
    if body.config is not None:
        s.config = _validate(s.kind, body.config)
    for k in ("name", "interval_minutes", "enabled"):
        v = getattr(body, k)
        if v is not None:
            setattr(s, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    from app.security import audit
    audit.record(db, "config.source", user=ctx.user, detail={"project_id": project_id, "source_id": source_id,
                                                              "action": "update"})
    return _out(s)


@router.delete("/{source_id}", status_code=204)
def delete_source(project_id: int, source_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> None:
    """Rimuove la fonte; i contenuti già raccolti restano (sono un dataset come gli altri)."""
    _require_project(db, project_id, ctx)
    db.delete(_get(db, project_id, source_id))
    db.commit()
    from app.security import audit
    audit.record(db, "config.source", user=ctx.user, detail={"project_id": project_id, "source_id": source_id,
                                                              "action": "delete"})


@router.post("/{source_id}/run")
def run_now(project_id: int, source_id: int, db: Session = Depends(get_db), ctx: AuthCtx = Depends(ADMIN)) -> dict:
    _require_project(db, project_id, ctx)
    s = _get(db, project_id, source_id)
    res = run_source(db, s, ctx.org_id)
    return {**res, "source": _out(s)}

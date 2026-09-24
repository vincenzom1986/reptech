"""API RepTech: dizionari (interscambio flussi), arricchimento, sezioni della dashboard."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user, require_role
from app.db import get_db
from app.models import DictionaryUpload, Project
from app.reptech import dictionaries_store as ds

router = APIRouter(prefix="/projects/{project_id}/reptech", tags=["reptech"])

MAX_NOTE = 200
MAX_DICT_BYTES = 20 * 1024 * 1024


def _reptech_project(db: Session, project_id: int, ctx: AuthCtx) -> Project:
    project = _require_project(db, project_id, ctx)      # 404 cross-org
    if project.kind != "reptech":
        raise HTTPException(status_code=409, detail="Funzione disponibile solo per i progetti RepTech")
    return project


def on_dictionary_changed(project_id: int, org_id: int | None) -> None:
    """Hook: un dizionario valido è stato caricato/rimosso → va ricalcolato l'arricchimento."""
    from app.api.reptech_jobs import start_enrichment_background
    start_enrichment_background(project_id, org_id)


def _upload_out(u: DictionaryUpload, today) -> dict:
    return {
        "id": u.id, "kind": u.kind, "filename": u.filename, "note": u.note, "user": u.user_label,
        "uploaded_at": u.uploaded_at.replace(tzinfo=None).isoformat() if u.uploaded_at else None,
        "effective_from": u.effective_from.isoformat(), "status": u.status, "errors": u.errors or [],
        "applied_now": u.applied_now, "deleted": u.deleted_at is not None,
        "can_delete": ds.can_delete(u),
        "in_force": u.status == "valid" and u.deleted_at is None and u.effective_from <= today,
    }


@router.post("/dictionaries", status_code=201)
async def upload_dictionary(
    project_id: int,
    kind: str = Form(...),
    note: str | None = Form(None),
    apply_now: bool = Form(False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(require_role("admin")),
) -> dict:
    _reptech_project(db, project_id, ctx)
    if kind not in ds.KINDS:
        raise HTTPException(status_code=422, detail=f"kind deve essere uno di {list(ds.KINDS)}")
    if note and len(note) > MAX_NOTE:
        raise HTTPException(status_code=422, detail=f"Le note non possono superare {MAX_NOTE} caratteri")
    content = await file.read()
    if len(content) > MAX_DICT_BYTES:
        raise HTTPException(status_code=413, detail="File troppo grande")
    user = ctx.user
    up = ds.store_upload(db, project_id, kind, file.filename or "dizionario.json", content, note,
                         user.id if user else None, apply_now=apply_now,
                         user_label=(user.name or user.email) if user else None)
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)
    return _upload_out(up, datetime.now(timezone.utc).date())


@router.get("/dictionaries")
def list_dictionaries(project_id: int, kind: str | None = Query(None), db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(get_current_user)) -> list[dict]:
    _reptech_project(db, project_id, ctx)
    q = db.query(DictionaryUpload).filter(DictionaryUpload.project_id == project_id)
    if kind:
        q = q.filter(DictionaryUpload.kind == kind)
    uploads = q.order_by(DictionaryUpload.uploaded_at.desc(), DictionaryUpload.id.desc()).all()
    today = datetime.now(timezone.utc).date()
    return [_upload_out(u, today) for u in uploads]


def _get_upload(db: Session, project_id: int, upload_id: int) -> DictionaryUpload:
    up = db.get(DictionaryUpload, upload_id)
    if up is None or up.project_id != project_id:
        raise HTTPException(status_code=404, detail="Caricamento non trovato")
    return up


@router.get("/dictionaries/{upload_id}/file")
def download_dictionary(project_id: int, upload_id: int, db: Session = Depends(get_db),
                        ctx: AuthCtx = Depends(get_current_user)) -> Response:
    _reptech_project(db, project_id, ctx)
    up = _get_upload(db, project_id, upload_id)
    return Response(up.content, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{up.filename}"'})


@router.delete("/dictionaries/{upload_id}", status_code=204)
def delete_dictionary(project_id: int, upload_id: int, db: Session = Depends(get_db),
                      ctx: AuthCtx = Depends(require_role("admin"))) -> None:
    _reptech_project(db, project_id, ctx)
    up = _get_upload(db, project_id, upload_id)
    if not ds.can_delete(up):
        raise HTTPException(status_code=409,
                            detail="Cancellazione consentita solo entro il giorno 10 e prima dell'entrata in vigore")
    up.deleted_at = datetime.now(timezone.utc)
    db.commit()
    if up.status == "valid":
        on_dictionary_changed(project_id, ctx.org_id)


# --- arricchimento -------------------------------------------------------------------------

@router.post("/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 ctx: AuthCtx = Depends(require_role("admin"))) -> dict:
    """Ricalcola l'arricchimento (enti, sentiment/topic, interlocuzioni). Riservato al Supervisor:
    la classificazione usa l'LLM configurato per l'organizzazione (costo)."""
    from app.api.reptech_jobs import start_enrichment_background
    _reptech_project(db, project_id, ctx)
    job = start_enrichment_background(project_id, ctx.org_id)
    return _job_out(job)


@router.get("/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    from app.api.reptech_jobs import _JOBS
    _reptech_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    return _job_out(job) if job else {"status": "idle"}


def _job_out(job: dict) -> dict:
    return {k: job.get(k) for k in ("status", "stage", "total", "done", "failed", "classified", "warning",
                                    "error")}

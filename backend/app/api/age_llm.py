"""Endpoint + job in background per l'affinamento LLM della fascia d'eta' (Fase 2),
funnel top-N autori per interazioni (mirror del job sentiment)."""
import threading
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.age_estimator import AgeEstimator, get_age_estimator
from app.ai.errors import AiUnavailableError
from app.ai.models import resolve_default_model
from app.api.analytics import _require_project
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.age import SOCIAL_CHANNELS
from app.metrics.sql_summary import _INTERACTIONS
from app.models import Mention

router = APIRouter()

_JOBS: dict[int, dict] = {}
_LOCK = threading.Lock()
_SESSION_FACTORY = None
_BATCH = 10
_UPDATE_CHUNK = 1000
_DEFAULT_TOP_N = 200
TOP_N_MIN, TOP_N_MAX = 1, 2000      # limiti di `top_n` (endpoint e stima del costo)
_TEXT_CAP = 600


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:
    threading.Thread(target=target, daemon=True).start()


def _eligible_authors_q(project_id: int):
    """Autori social non ancora 'llm' (con almeno una riga eleggibile), ordinabili per interazioni."""
    return (select(Mention.author_handle, func.sum(_INTERACTIONS).label("inter"))
            .where(Mention.project_id == project_id,
                   Mention.author_handle.isnot(None),
                   func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                   Mention.spam.isnot(True),
                   Mention.is_duplicate.isnot(True),
                   or_(Mention.age_source.is_(None), Mention.age_source != "llm"))
            .group_by(Mention.author_handle))


def _top_authors(db: Session, project_id: int, top_n: int) -> list[str]:
    # tie-break deterministico: _INTERACTIONS usa coalesce -> 0.0 (non NULL), e sui dati
    # reali (interazioni valorizzate ~36%) moltissimi autori pareggiano a 0 -> senza un
    # secondo criterio l'ordine tra i pari (e quindi il top-N) non è riproducibile tra run.
    q = _eligible_authors_q(project_id).order_by(
        func.sum(_INTERACTIONS).desc(), Mention.author_handle).limit(top_n)
    return [a for (a, _) in db.execute(q).all()]


def _author_profile(db: Session, project_id: int, author: str) -> dict:
    rows = db.execute(select(Mention.channel, Mention.text).where(
        Mention.project_id == project_id, Mention.author_handle == author,
        func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
        Mention.spam.isnot(True), Mention.is_duplicate.isnot(True))).all()
    channels = [(c or "").strip().lower() for c, _ in rows if c]
    dominant = Counter(channels).most_common(1)[0][0] if channels else None
    text = " ".join(t for _, t in rows if t)[:_TEXT_CAP]
    return {"channel": dominant, "text": text}


def age_profile_batches(db: Session, project_id: int, authors: list[str]):
    """(autori, profili) a lotti di `_BATCH`, nell'ordine del top-N: stessa selezione per il job
    vero e per la stima del costo (gli autori vengono da `_top_authors`)."""
    for i in range(0, len(authors), _BATCH):
        batch = authors[i:i + _BATCH]
        yield batch, [_author_profile(db, project_id, a) for a in batch]


def _run_job(project_id: int, estimator: AgeEstimator, org_id, top_n: int,
             user_id: int | None = None) -> None:
    # gira in un thread: la ContextVar dell'endpoint non arriva qui → contesto impostato nel worker
    with ai_context("age_refine", project_id=project_id, user_id=user_id):
        _run_job_body(project_id, estimator, org_id, top_n)


def _run_job_body(project_id: int, estimator: AgeEstimator, org_id, top_n: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        authors = _top_authors(db, project_id, top_n)
        job["total"] = len(authors)
        for batch, profiles in age_profile_batches(db, project_id, authors):
            try:
                out = estimator.estimate(profiles, db=db, org_id=org_id)
            except AiUnavailableError as exc:
                job["status"], job["stop_reason"] = "stopped", exc.code   # stop pulito, non «falliti»
                break
            except Exception:
                out = None
            if out is None:
                job["failed"] += len(batch)
                continue
            for author, res in zip(batch, out):
                ids = [mid for (mid,) in db.execute(select(Mention.id).where(
                    Mention.project_id == project_id, Mention.author_handle == author,
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True), Mention.is_duplicate.isnot(True))).all()]
                for j in range(0, len(ids), _UPDATE_CHUNK):
                    db.query(Mention).filter(Mention.id.in_(ids[j:j + _UPDATE_CHUNK])).update(
                        {"estimated_age_band": res["band"], "age_confidence": res["confidence"],
                         "age_source": "llm"}, synchronize_session=False)
                db.commit()
                job["done"] += 1
        if job["status"] != "stopped":
            job["status"] = "done"
    except Exception:
        if db is not None:
            db.rollback()
        job["status"] = "error"
    finally:
        if db is not None:
            db.close()
        graph_cache.panels.clear()
        graph_cache.brand_ids.clear()
        graph_cache.clear()


def _remaining(db: Session, project_id: int) -> int:
    return db.execute(select(func.count()).select_from(_eligible_authors_q(project_id).subquery())).scalar() or 0


@router.post("/projects/{project_id}/age/refine", status_code=202)
def start_refine(project_id: int, top_n: int = Query(_DEFAULT_TOP_N, ge=TOP_N_MIN, le=TOP_N_MAX),
                 db: Session = Depends(get_db),
                 estimator: AgeEstimator = Depends(get_age_estimator),
                 ctx: AuthCtx = Depends(get_current_user),
                 _ai: AuthCtx = Depends(require_ai_enabled)) -> dict:
    _require_project(db, project_id, ctx)
    resolve_default_model(db, ctx.org_id)   # pre-flight: org senza chiave → 409 (handler globale)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Affinamento già in corso")
        total = min(top_n, _remaining(db, project_id))
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0}
    try:
        uid = ctx.user.id
        _spawn(lambda: _run_job(project_id, estimator, ctx.org_id, top_n, uid))
    except Exception:
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/age/refine/status")
def refine_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    remaining = _remaining(db, project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "failed": 0, "remaining": remaining}
    return {"status": job["status"], "total": job["total"], "done": job["done"],
            "failed": job["failed"], "remaining": remaining, "stop_reason": job.get("stop_reason")}

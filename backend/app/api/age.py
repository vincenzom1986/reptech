import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, sessionmaker

from app.api.analytics import _require_project
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.metrics.age import SOCIAL_CHANNELS, estimate_age_for_author
from app.models import Mention

router = APIRouter()

_JOBS: dict[int, dict] = {}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine (pattern sentiment)
_UPDATE_CHUNK = 1000


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:  # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _target_filter(q, project_id: int):
    return q.filter(Mention.project_id == project_id,
                    Mention.author_handle.isnot(None),
                    Mention.estimated_age_band.is_(None),
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True))


def _run_job(project_id: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        rows = _target_filter(
            db.query(Mention.id, Mention.author_handle, Mention.channel, Mention.text),
            project_id).all()
        by_author: dict[str, list] = {}
        for mid, author, channel, text in rows:
            by_author.setdefault(author, []).append((mid, channel, text))
        job["total"] = len(by_author)
        for author, arows in by_author.items():
            band, conf = estimate_age_for_author([(c, t) for _, c, t in arows])
            ids = [mid for mid, _, _ in arows]
            for i in range(0, len(ids), _UPDATE_CHUNK):
                db.query(Mention).filter(Mention.id.in_(ids[i:i + _UPDATE_CHUNK])).update(
                    {"estimated_age_band": band, "age_confidence": conf},
                    synchronize_session=False)
            db.commit()
            job["done"] += 1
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
        graph_cache.exec_summary.clear()
        try:
            from app.metrics.daily_store import rebuild_metrics_daily
            fresh = _session_factory()()
            try:
                rebuild_metrics_daily(fresh, project_id, force=True)
            finally:
                fresh.close()
        except Exception:
            pass


def _remaining(db: Session, project_id: int) -> int:
    return _target_filter(
        db.query(func.count(func.distinct(Mention.author_handle))), project_id).scalar() or 0


@router.post("/projects/{project_id}/age/estimate", status_code=202)
def start_estimate(project_id: int, db: Session = Depends(get_db),
                   ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Stima già in corso")
        total = _remaining(db, project_id)
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0}
    try:
        _spawn(lambda: _run_job(project_id))
    except Exception:
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/age/status")
def estimate_status(project_id: int, db: Session = Depends(get_db),
                    ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    job = _JOBS.get(project_id)
    remaining = _remaining(db, project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "remaining": remaining}
    return {"status": job["status"], "total": job["total"], "done": job["done"],
            "remaining": remaining}

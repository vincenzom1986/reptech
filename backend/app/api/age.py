import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
    llm_authors = select(Mention.author_handle).where(
        Mention.project_id == project_id,
        Mention.age_source == "llm",
        Mention.author_handle.isnot(None))
    return q.filter(Mention.project_id == project_id,
                    Mention.author_handle.isnot(None),
                    Mention.estimated_age_band.is_(None),
                    func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True),
                    Mention.author_handle.notin_(llm_authors))


def _run_job(project_id: int) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        # autori con >=1 riga social NON ancora stimata (il target da (ri)elaborare)
        target_authors = [a for (a,) in
                          _target_filter(db.query(Mention.author_handle), project_id).distinct().all()]
        job["total"] = len(target_authors)
        for author in target_authors:
            # Ri-controllo: un job LLM concorrente (age_llm.py, _JOBS separato) può aver
            # affinato questo autore DOPO lo snapshot di target_authors (le due card sono
            # affiancate in Dati). Senza questo check l'euristica sovrascriverebbe (gratis)
            # il lavoro LLM (pagato). L'autore 'llm' è di proprietà dell'LLM.
            if db.query(Mention.id).filter(
                    Mention.project_id == project_id,
                    Mention.author_handle == author,
                    Mention.age_source == "llm").first() is not None:
                job["done"] += 1
                continue
            # TUTTE le righe social dell'autore (anche già stimate) → coerenza per-autore
            arows = (db.query(Mention.id, Mention.channel, Mention.text).filter(
                Mention.project_id == project_id,
                Mention.author_handle == author,
                func.lower(Mention.channel).in_(SOCIAL_CHANNELS),
                Mention.spam.isnot(True),
                Mention.is_duplicate.isnot(True)).all())
            band, conf = estimate_age_for_author([(c, t) for _, c, t in arows])
            ids = [mid for mid, _, _ in arows]
            for i in range(0, len(ids), _UPDATE_CHUNK):
                db.query(Mention).filter(Mention.id.in_(ids[i:i + _UPDATE_CHUNK])).update(
                    {"estimated_age_band": band, "age_confidence": conf,
                     "age_source": "heuristic"}, synchronize_session=False)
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

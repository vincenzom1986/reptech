"""Endpoint + job in background per l'arricchimento del sentiment mancante."""
import threading

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.errors import AiUnavailableError
from app.ai.models import resolve_default_model
from app.ai.sentiment import SentimentScorer, get_sentiment_scorer
from app.api.analytics import _require_project
from app.ai.policy import require_ai_enabled
from app.ai.usage import ai_context
from app.api.deps import AuthCtx, get_current_user
from app.db import get_db
from app.metrics import graph_cache
from app.models.mention import Mention

router = APIRouter(tags=["sentiment"])

_BATCH = 20
_JOBS: dict[int, dict] = {}          # {project_id: {status, total, done, failed[, stop_reason]}}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:          # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def _target_filter(q, project_id: int):
    return q.filter(Mention.project_id == project_id,
                    Mention.sentiment.is_(None),
                    Mention.text.isnot(None),
                    Mention.spam.isnot(True),
                    Mention.is_duplicate.isnot(True))


def sentiment_target_query(db: Session, project_id: int, *cols):
    """Righe senza sentiment nell'ordine in cui il job le manda all'LLM a lotti di `_BATCH`:
    stessa selezione per il job vero e per la stima del costo."""
    return _target_filter(db.query(*cols), project_id).order_by(Mention.id)


def _run_job(project_id: int, scorer: SentimentScorer, org_id: int | None,
             user_id: int | None = None) -> None:
    # gira in un thread: la ContextVar dell'endpoint non arriva qui → contesto impostato nel worker
    with ai_context("sentiment", project_id=project_id, user_id=user_id):
        _run_job_body(project_id, scorer, org_id)


def _run_job_body(project_id: int, scorer: SentimentScorer, org_id: int | None) -> None:
    job = _JOBS[project_id]
    db = None
    try:
        db = _session_factory()()
        while True:
            rows = (sentiment_target_query(db, project_id, Mention.id, Mention.text)
                    .limit(_BATCH).offset(job["failed"]).all())
            if not rows:
                break
            scores = None
            try:
                scores = scorer.score([t for _, t in rows], db=db, org_id=org_id)
            except AiUnavailableError as exc:
                # AI spenta/tetto/chiave tolta a metà: ci si ferma puliti, i batch già fatti
                # restano salvati e quelli rimasti NON sono «falliti» (si riprendono dopo)
                job["status"], job["stop_reason"] = "stopped", exc.code
                break
            except Exception:
                scores = None
            if scores is None:
                job["failed"] += len(rows)
                continue
            for (mid, _), s in zip(rows, scores):
                db.query(Mention).filter(Mention.id == mid).update({"sentiment": s})
            db.commit()
            job["done"] += len(rows)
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
        try:
            from app.metrics.daily_store import rebuild_metrics_daily
            fresh = _session_factory()()
            try:
                # force=True: l'UPDATE del sentiment e' in-place, count(Mention)
                # invariato -> il marker count-based non rileva la mutazione e il
                # rebuild di default sarebbe un no-op (store stantio). Finestra
                # transitoria accettata: i batch committano il sentiment durante
                # il job, lo store si allinea una sola volta qui a fine job.
                rebuild_metrics_daily(fresh, project_id, force=True)
            finally:
                fresh.close()
        except Exception:
            pass  # best-effort: il prossimo ingest/self-heal ricostruisce


@router.post("/projects/{project_id}/sentiment/enrich", status_code=202)
def start_enrich(project_id: int, db: Session = Depends(get_db),
                 scorer: SentimentScorer = Depends(get_sentiment_scorer),
                 ctx: AuthCtx = Depends(get_current_user),
                 _ai: AuthCtx = Depends(require_ai_enabled)) -> dict:
    _require_project(db, project_id, ctx)
    # Pre-flight: org senza chiavi LLM → AiUnavailableError(no_provider) → 409 chiaro
    # (handler globale in main.py) PRIMA di registrare il job; altrimenti il job
    # partirebbe e finirebbe "done" con done=0/failed=N senza indicare la causa.
    resolve_default_model(db, ctx.org_id)
    with _LOCK:
        if _JOBS.get(project_id, {}).get("status") == "running":
            raise HTTPException(status_code=409, detail="Arricchimento gia' in corso")
        total = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
        _JOBS[project_id] = {"status": "running", "total": total, "done": 0, "failed": 0}
    try:
        uid = ctx.user.id
        _spawn(lambda: _run_job(project_id, scorer, ctx.org_id, uid))
    except Exception:
        # Thread.start() può fallire (es. risorse esaurite): senza questo il job
        # resterebbe "running" per sempre → tutti i POST futuri 409 fino al riavvio.
        _JOBS[project_id]["status"] = "error"
        raise HTTPException(status_code=500, detail="Avvio del job non riuscito")
    return {"total": total}


@router.get("/projects/{project_id}/sentiment/enrich/status")
def enrich_status(project_id: int, db: Session = Depends(get_db),
                  ctx: AuthCtx = Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    remaining = _target_filter(db.query(func.count(Mention.id)), project_id).scalar() or 0
    job = _JOBS.get(project_id)
    if job is None:
        return {"status": "idle", "total": 0, "done": 0, "failed": 0, "remaining": remaining}
    return {**job, "stop_reason": job.get("stop_reason"), "remaining": remaining}

"""Job di arricchimento RepTech per progetto (pattern di app/api/sentiment.py).

Un solo job per progetto alla volta; una richiesta che arriva mentre il job gira imposta
`rerun` e il job riparte una volta finito (dizionario caricato durante un arricchimento).
"""
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)

_JOBS: dict[int, dict] = {}          # {project_id: {status, stage, total, done, failed, rerun, error[, stop_reason]}}
_LOCK = threading.Lock()
_SESSION_FACTORY = None              # i test lo puntano al loro engine


def _session_factory():
    if _SESSION_FACTORY is not None:
        return _SESSION_FACTORY
    from app.db import SessionLocal
    return SessionLocal


def _spawn(target) -> None:          # seam: i test lo rendono inline/no-op
    threading.Thread(target=target, daemon=True).start()


def start_enrichment_background(project_id: int, org_id: int | None = None) -> dict:
    """Accoda l'arricchimento del progetto. Idempotente se un job è già in corso (→ rerun)."""
    with _LOCK:
        job = _JOBS.get(project_id)
        if job and job["status"] == "running":
            job["rerun"] = True
            return job
        job = {"status": "running", "stage": "queued", "kind": "enrich", "total": 0, "done": 0, "failed": 0,
               "rerun": False, "error": None, "org_id": org_id}
        _JOBS[project_id] = job
    _spawn(lambda: _run_job(project_id))
    return job


def start_model_job(project_id: int, org_id: int | None, kind: str, work) -> dict | None:
    """Job sul registro modelli (classificazione con un modello, attivazione) nello STESSO slot
    dell'arricchimento: mai due scritture concorrenti sulle righe del progetto. None se occupato.
    `work(db, job)`; un arricchimento richiesto nel frattempo parte subito dopo (rerun)."""
    with _LOCK:
        job = _JOBS.get(project_id)
        if job and job["status"] == "running":
            return None
        job = {"status": "running", "stage": kind, "kind": kind, "total": 0, "done": 0, "failed": 0,
               "rerun": False, "error": None, "org_id": org_id}
        _JOBS[project_id] = job
    _spawn(lambda: _run_job(project_id, work))
    return job


def _run_job(project_id: int, work=None) -> None:
    from app.reptech.pipeline import run_pipeline
    job = _JOBS[project_id]
    while True:
        db = None
        try:
            db = _session_factory()()
            if work is not None:
                work(db, job)
            else:
                run_pipeline(db, project_id, job)
            # AI spenta a metà classificazione: stop pulito dichiarato (i batch rimasti non sono «falliti»)
            job["status"] = "stopped" if job.get("stop_reason") else "done"
        except Exception as exc:  # noqa: BLE001 — il job non deve abbattere il processo
            logger.exception("reptech: arricchimento fallito per il progetto %s", project_id)
            job["status"], job["error"] = "error", str(exc)[:300]
        finally:
            if db is not None:
                db.close()
        with _LOCK:
            if job["status"] == "done" and job.get("rerun"):
                job.update(status="running", rerun=False, stage="queued", done=0, failed=0, kind="enrich",
                           stop_reason=None)
                work = None                          # dopo un job modelli, l'arricchimento richiesto
                continue
            break

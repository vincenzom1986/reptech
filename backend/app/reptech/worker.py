"""Worker ML RepTech: consuma la coda `rdi_run` (valutazione su dataset, con precedenza: è
interattiva) e la coda `topic_model_run` (topic modelling non supervisionato).

Avvio: `python -m app.reptech.worker` (immagine `Dockerfile.ml` con torch/BERTopic, servizio compose
`ml-worker` sotto il profilo `ml`). Un worker per installazione: all'avvio le run rimaste `running`
tornano in coda. Il backend web non dipende da torch: accoda soltanto.
"""
from __future__ import annotations

import logging
import time

from app.config import settings
from app.db import SessionLocal
from app.reptech.topic_model import claim_next_run, get_topic_modeler, process_run, requeue_stale

logger = logging.getLogger("reptech.worker")


def run_rdi_once(session_factory=SessionLocal, **kw) -> bool:
    """Elabora al più un giro di valutazione su dataset. True se ne ha trovato uno."""
    from app.reptech import rdi_jobs
    with session_factory() as db:
        run = rdi_jobs.claim_next(db)
        if run is None:
            return False
        run_id = run.id
    logger.info("rdi: giro %s avviato", run_id)
    status = rdi_jobs.process(session_factory, run_id, **kw)
    logger.info("rdi: giro %s → %s", run_id, status)
    return True


def run_once(session_factory=SessionLocal, modeler_factory=get_topic_modeler) -> bool:
    """Elabora al più un lavoro (prima la valutazione su dataset). True se ne ha trovato uno."""
    if run_rdi_once(session_factory):
        return True
    with session_factory() as db:
        run = claim_next_run(db)
        if run is None:
            return False
        logger.info("topic model: run %s (progetto %s) avviata", run.id, run.project_id)
        run = process_run(db, run, modeler_factory())
        logger.info("topic model: run %s → %s %s", run.id, run.status, run.n_docs or run.error or "")
        return True


def main() -> None:  # pragma: no cover — loop infinito
    from app.observability import configure_logging
    configure_logging(settings)
    from app.reptech import rdi_jobs
    with SessionLocal() as db:
        n = requeue_stale(db) + rdi_jobs.requeue_stale(db)
        info = rdi_jobs.worker_info()
        rdi_jobs.beat(db, "ml", info)
    logger.info("worker ML avviato (embedding=%s, lavori rimessi in coda=%s)", settings.topic_embedding, n)
    last_beat = time.monotonic()
    while True:
        try:
            if time.monotonic() - last_beat > 20:
                with SessionLocal() as db:
                    rdi_jobs.beat(db, "ml")
                last_beat = time.monotonic()
            if not run_once():
                time.sleep(settings.topic_worker_poll_seconds)
        except Exception:  # noqa: BLE001 — DB momentaneamente irraggiungibile: si riprova
            logger.exception("worker ML: errore nel ciclo")
            time.sleep(settings.topic_worker_poll_seconds)


if __name__ == "__main__":
    main()

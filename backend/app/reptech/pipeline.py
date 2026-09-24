"""Pipeline di arricchimento RepTech: enti → classificazione → interlocuzioni, poi cache pulite."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.reptech.classifier import get_reptech_classifier
from app.reptech.enrich import run_entities
from app.reptech.exclusions import run_exclusions
from app.reptech.interlocutions import run_interlocutions

logger = logging.getLogger(__name__)

CLASSIFIER_FACTORY = get_reptech_classifier      # seam: i test lo sostituiscono con un Fake


def _clear_caches() -> None:
    from app.metrics import graph_cache
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.clear()
    graph_cache.exec_summary.clear()


def run_pipeline(db: Session, project_id: int, job: dict) -> None:
    from app.ai.models import NoProviderConfiguredError, resolve_default_model
    from app.reptech.classifier import run_classification

    try:
        job["stage"] = "entities"
        run_entities(db, project_id, job)

        job["stage"] = "exclusions"
        job["excluded"] = run_exclusions(db, project_id)

        job["stage"] = "classification"
        org_id = job.get("org_id")
        classifier = CLASSIFIER_FACTORY()
        try:
            if org_id is not None and getattr(classifier, "model", "fake") is None:
                resolve_default_model(db, org_id)      # pre-flight: org senza chiavi LLM
            stats = run_classification(db, project_id, classifier, org_id=org_id, job=job)
            job["classified"], job["failed"] = stats["done"], stats["failed"]
        except NoProviderConfiguredError:
            # ripiego deterministico: nessun costo né rete, dichiarato come tale
            from app.reptech.core.lexicon import LexiconReptechClassifier
            stats = run_classification(db, project_id, LexiconReptechClassifier(), org_id=org_id, job=job)
            job["classified"], job["failed"] = stats["done"], stats["failed"]
            job["warning"] = ("Nessuna chiave LLM configurata: sentiment e interlocuzioni stimati con il "
                              "classificatore lessicale di ripiego (meno accurato). Aggiungi una chiave in "
                              "Impostazioni e ricalcola.")

        from app.reptech.classifier import apply_topic_rules
        job["stage"] = "topics"
        apply_topic_rules(db, project_id)       # anche lo storico già classificato (solo regex)

        job["stage"] = "interlocutions"
        run_interlocutions(db, project_id, job)

        # topic generali: il fit (pesante) lo fa il worker ML; qui si accoda soltanto
        from app.reptech.topic_model import enqueue_run
        enqueue_run(db, project_id, requested_by="arricchimento")
        job["stage"] = "done"
    finally:
        _clear_caches()

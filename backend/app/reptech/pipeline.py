"""Pipeline di arricchimento RepTech: enti → classificazione → interlocuzioni, poi cache pulite."""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.reptech.enrich import run_entities
from app.reptech.exclusions import run_exclusions
from app.reptech.interlocutions import run_interlocutions

logger = logging.getLogger(__name__)


def _lexicon_classifier():
    from app.reptech.core.lexicon import LexiconReptechClassifier
    return LexiconReptechClassifier()


# Classificatore della pipeline automatica: SEMPRE il lessico gratuito (AI opzionale: l'LLM parte solo
# da «Esegui modello» in Monitoraggio modelli). Seam: i test lo sostituiscono con un Fake.
CLASSIFIER_FACTORY = _lexicon_classifier


def _clear_caches() -> None:
    from app.metrics import graph_cache
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.clear()


def run_pipeline(db: Session, project_id: int, job: dict) -> None:
    from app.reptech.classifier import run_classification

    try:
        job["stage"] = "entities"
        run_entities(db, project_id, job)

        job["stage"] = "exclusions"
        job["excluded"] = run_exclusions(db, project_id)

        job["stage"] = "classification"
        org_id = job.get("org_id")
        from app.reptech import registry
        registry.ensure_registry(db, project_id)       # recupera lo storico: un LLM già attivo resta tale
        stats = run_classification(db, project_id, CLASSIFIER_FACTORY(), org_id=org_id, job=job)
        job["classified"], job["failed"] = stats["done"], stats["failed"]
        active = registry.active_model(db, project_id)
        if active is not None and active.backend == "llm":
            job["warning"] = ("Nuovi contenuti classificati con il lessico (gratuito). Per usare il modello AI "
                              "attivo avvia «Esegui modello» in Monitoraggio modelli: vedrai prima la stima "
                              "del costo.")

        from app.reptech.classifier import apply_tone, apply_topic_rules
        job["stage"] = "topics"
        apply_topic_rules(db, project_id)       # anche lo storico già classificato (solo regex)
        job["stage"] = "tone"
        apply_tone(db, project_id)              # tono con le regole per i post che non l'hanno (storico)

        job["stage"] = "interlocutions"
        run_interlocutions(db, project_id, job)

        # topic generali: il fit (pesante) lo fa il worker ML; qui si accoda soltanto
        from app.reptech.topic_model import enqueue_run
        enqueue_run(db, project_id, requested_by="arricchimento")
        job["stage"] = "done"
    finally:
        _clear_caches()

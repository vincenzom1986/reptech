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


def _pick_classifier(db: Session, project_id: int):
    """Il modello ATTIVO del progetto se ricostruibile (LLM con id salvato); altrimenti il default
    (anche quando l'attivo è il ripiego lessicale: appena ci sono chiavi si torna all'LLM)."""
    from app.reptech import registry
    registry.ensure_registry(db, project_id)
    active = registry.active_model(db, project_id)
    if active is not None and active.backend == "llm":
        clf = registry.classifier_for(active)
        if clf is not None:
            return clf
    return CLASSIFIER_FACTORY()


def run_pipeline(db: Session, project_id: int, job: dict, *, backlog: bool = False) -> None:
    """Enti → esclusioni → classificazione → argomenti → tono → interlocuzioni. `backlog` vero solo
    da «Ricalcola» (D15): la classificazione valuta anche le coppie arretrate dei contenuti già
    classificati (`classifier._pairs_to_classify`)."""
    from app.ai.models import NoProviderConfiguredError, resolve_default_model
    from app.reptech.classifier import run_classification

    try:
        job["stage"] = "entities"
        run_entities(db, project_id, job)

        job["stage"] = "exclusions"
        job["excluded"] = run_exclusions(db, project_id)

        job["stage"] = "classification"
        org_id = job.get("org_id")
        classifier = _pick_classifier(db, project_id)
        try:
            if org_id is not None and getattr(classifier, "backend", None) == "llm":
                # pre-flight (org senza chiavi → ripiego) e modello concreto: nel registro finisce
                # l'id reale del modello, non un "default" che cambierebbe nel tempo
                default = resolve_default_model(db, org_id)
                if classifier.model is None:
                    from app.reptech.classifier import LiteLLMReptechClassifier
                    classifier = LiteLLMReptechClassifier(model=default)
            stats = run_classification(db, project_id, classifier, org_id=org_id, job=job,
                                       backlog=backlog)
            job["classified"], job["failed"] = stats["done"], stats["failed"]
        except NoProviderConfiguredError:
            # ripiego deterministico: nessun costo né rete, dichiarato come tale
            from app.reptech.core.lexicon import LexiconReptechClassifier
            stats = run_classification(db, project_id, LexiconReptechClassifier(), org_id=org_id, job=job,
                                       backlog=backlog)
            job["classified"], job["failed"] = stats["done"], stats["failed"]
            job["warning"] = ("Nessuna chiave LLM configurata: sentiment e interlocuzioni stimati con il "
                              "classificatore lessicale di ripiego (meno accurato). Aggiungi una chiave in "
                              "Impostazioni e ricalcola con un modello LLM da Monitoraggio modelli.")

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

"""Registro dei modelli di classificazione RepTech (RF-IA-RETR-OBB-001, RF-IA-MOD-OBB-002).

Ogni modello usato lascia una riga in `reptech_model` e i suoi risultati in `mention_prediction`:
più versioni convivono, si confrontano sulle stesse mention e si scelgono nei risultati e nel
playground. Il modello ATTIVO è quello i cui risultati alimentano `mention_enrichment` (la
dashboard); attivarne un altro copia le sue predizioni e ricalcola topic e interlocuzioni.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import MentionEnrichment, MentionEntity, MentionPrediction, ReptechModel

REBUILDABLE = ("llm", "lexicon")          # backend ricostruibili dai soli parametri salvati


def backend_of(classifier) -> str:
    b = getattr(classifier, "backend", None)
    if b:
        return b
    v = getattr(classifier, "version", "") or ""
    return "lexicon" if v.startswith("lexicon") else ("llm" if v.startswith("llm:") else "other")


def label_of(version: str, backend: str) -> str:
    """Etichetta leggibile per i menu (la versione completa resta nel tooltip)."""
    if backend == "lexicon":
        return "Classificatore lessicale (ripiego senza LLM)"
    if backend == "llm" and version.startswith("llm:"):
        body, _, prompt = version[4:].rpartition("@")
        return f"LLM {body.split('/')[-1]} · prompt {prompt}"
    return version


def register(db: Session, project_id: int, classifier, *, activate_if_none: bool = False) -> ReptechModel:
    """Riga del registro per il classificatore (creata al primo uso). Se il progetto non ha ancora
    un modello attivo — o ha solo il ripiego lessicale — e `activate_if_none`, diventa l'attivo."""
    version = classifier.version
    backend = backend_of(classifier)
    m = (db.query(ReptechModel).filter(ReptechModel.project_id == project_id, ReptechModel.version == version)
         .first())
    if m is None:
        params = {"llm_model": classifier.model} if backend == "llm" and getattr(classifier, "model", None) else {}
        m = ReptechModel(project_id=project_id, version=version, backend=backend, params=params,
                         label=label_of(version, backend), active=False)
        db.add(m)
        db.flush()
    if activate_if_none:
        cur = active_model(db, project_id)
        if cur is None or (cur.backend == "lexicon" and backend != "lexicon"):
            _set_active_flag(db, project_id, m.id)
    db.commit()
    return m


def active_model(db: Session, project_id: int) -> ReptechModel | None:
    return (db.query(ReptechModel).filter(ReptechModel.project_id == project_id, ReptechModel.active.is_(True))
            .first())


def get_model(db: Session, project_id: int, model_id: int) -> ReptechModel | None:
    m = db.get(ReptechModel, model_id)
    return m if m is not None and m.project_id == project_id else None


def _set_active_flag(db: Session, project_id: int, model_id: int) -> None:
    (db.query(ReptechModel).filter(ReptechModel.project_id == project_id)
     .update({ReptechModel.active: ReptechModel.id == model_id}, synchronize_session=False))


def list_models(db: Session, project_id: int) -> list[dict]:
    counts = dict(db.query(MentionPrediction.model_id, func.count(MentionPrediction.id))
                  .filter(MentionPrediction.project_id == project_id).group_by(MentionPrediction.model_id).all())
    out = []
    for m in db.query(ReptechModel).filter(ReptechModel.project_id == project_id).order_by(ReptechModel.id):
        out.append({"id": m.id, "version": m.version, "backend": m.backend, "label": m.label or m.version,
                    "params": m.params or {}, "active": bool(m.active), "predictions": counts.get(m.id, 0),
                    "created_at": m.created_at.replace(tzinfo=None).isoformat() if m.created_at else None,
                    "rebuildable": m.backend in REBUILDABLE})
    return out


def classifier_for(m: ReptechModel):
    """Ricostruisce il classificatore di una riga del registro (None se non ricostruibile)."""
    if m.backend == "llm" and (m.params or {}).get("llm_model"):
        from app.reptech.classifier import LiteLLMReptechClassifier
        return LiteLLMReptechClassifier(model=m.params["llm_model"])
    if m.backend == "lexicon":
        from app.reptech.core.lexicon import LexiconReptechClassifier
        return LexiconReptechClassifier()
    return None


def ensure_registry(db: Session, project_id: int, batch: int = 2000) -> int:
    """Recupero dello storico: righe classificate prima del registro (ondate 1-2) → un modello per
    versione salvata in `model_versions.sentiment` e le relative predizioni. Idempotente: agisce
    solo se il progetto non ha ancora modelli registrati. Ritorna le predizioni create."""
    if db.query(ReptechModel.id).filter(ReptechModel.project_id == project_id).first() is not None:
        return 0
    E = MentionEnrichment
    base = db.query(E).filter(E.project_id == project_id, E.sentiment_class.isnot(None))
    models: dict[str, ReptechModel] = {}
    used: dict[str, int] = {}
    created, last_id = 0, 0
    while True:
        chunk = base.filter(E.mention_id > last_id).order_by(E.mention_id).limit(batch).all()
        if not chunk:
            break
        last_id = chunk[-1].mention_id
        for e in chunk:
            mv = e.model_versions or {}
            version = mv.get("sentiment") or "sconosciuto"
            m = models.get(version)
            if m is None:
                backend = "lexicon" if version.startswith("lexicon") else ("llm" if version.startswith("llm:") else "other")
                llm = version[4:].rpartition("@")[0] if backend == "llm" else ""
                m = ReptechModel(project_id=project_id, version=version, backend=backend,
                                 params={"llm_model": llm} if llm and llm != "default" else {},
                                 label=label_of(version, backend), active=False)
                db.add(m)
                db.flush()
                models[version] = m
            used[version] = used.get(version, 0) + 1
            db.add(MentionPrediction(project_id=project_id, mention_id=e.mention_id, model_id=m.id,
                                     sentiment_class=e.sentiment_class, sentiment_score=e.sentiment_score,
                                     sentiment_score_method=e.sentiment_score_method,
                                     sentiment_rationale=e.sentiment_rationale, is_interlocution=e.is_interlocution,
                                     llm_topics=list(mv.get("llm_topics") or [])))
            created += 1
        db.commit()
    if used:
        top = max(used, key=lambda v: (used[v], v))            # il modello con più righe diventa l'attivo
        _set_active_flag(db, project_id, models[top].id)
        db.commit()
    return created


def activate(db: Session, project_id: int, model_id: int, job: dict | None = None, batch: int = 1000) -> int:
    """Attiva un modello: le sue predizioni sostituiscono i risultati della dashboard (righe senza
    predizione di quel modello restano col modello precedente), poi topic e interlocuzioni si
    ricalcolano. Ritorna le righe aggiornate.

    D14: le predizioni esistono solo per l'ente principale. Si scrivono sul contenuto e sulla sua
    coppia principale; le altre coppie del progetto tornano da valutare (tutti i campi di valutazione
    vuoti), così nessun indicatore mescola i giudizi di due modelli."""
    from app.reptech.classifier import TONE_FIELDS, apply_tone, apply_topic_rules
    from app.reptech.interlocutions import run_interlocutions
    from app.reptech.pairs import EVAL_FIELDS, copy_eval
    m = get_model(db, project_id, model_id)
    if m is None:
        raise ValueError("modello non trovato")
    E, P = MentionEnrichment, MentionPrediction
    base = (db.query(E, P).join(P, (P.mention_id == E.mention_id) & (P.model_id == model_id))
            .filter(E.project_id == project_id, E.excluded_reason.is_(None)))
    now = datetime.now(timezone.utc)
    n, last_id = 0, 0
    while True:
        chunk = base.filter(E.mention_id > last_id).order_by(E.mention_id).limit(batch).all()
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        principal = {(pe.mention_id, pe.entity_key): pe for pe in db.query(MentionEntity).filter(
            MentionEntity.mention_id.in_([e.mention_id for e, _ in chunk]), MentionEntity.is_target.is_(True))}
        for e, p in chunk:
            e.sentiment_class, e.sentiment_score = p.sentiment_class, p.sentiment_score
            e.sentiment_score_method = p.sentiment_score_method
            e.sentiment_rationale, e.is_interlocution = p.sentiment_rationale, p.is_interlocution
            for f in TONE_FIELDS:                      # il tono segue il modello (None → regole dopo)
                setattr(e, f, getattr(p, f))
            e.model_versions = {**(e.model_versions or {}), "sentiment": m.version, "llm_topics": list(p.llm_topics or [])}
            e.classified_at = now
            pair = principal.get((e.mention_id, e.target_entity))
            if pair is not None:
                copy_eval(e, pair)
            n += 1
        db.commit()
    # le altre coppie (non dell'ente principale) tornano da valutare
    is_principal = (db.query(E.mention_id).filter(E.mention_id == MentionEntity.mention_id,
                                                  E.target_entity == MentionEntity.entity_key).exists())
    (db.query(MentionEntity)
     .filter(MentionEntity.project_id == project_id,
             ~(MentionEntity.is_target.is_(True) & is_principal))
     .update({f: None for f in EVAL_FIELDS}, synchronize_session=False))
    db.commit()
    _set_active_flag(db, project_id, model_id)
    db.commit()
    if job is not None:
        job["stage"] = "topics"
    apply_topic_rules(db, project_id)
    apply_tone(db, project_id)
    if job is not None:
        job["stage"] = "interlocutions"
    run_interlocutions(db, project_id)
    return n

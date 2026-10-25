"""Arricchimento RepTech — stadio B: sentiment a 5 classi, topic del Dizionario Tematico, interlocuzione.

Backend `llm` (MVP): stesso prompt/parser della distillazione e delle linee guida degli annotatori
(`core.llm_labeler`), sul testo MASCHERATO verso l'ente target. Sarà affiancato dal modello
addestrato (router per task) senza cambiare lo schema dei risultati.

Topic: primario dalle regole del Dizionario Tematico (evidenza = keyword colpite); i topic proposti
dall'LLM diventano secondari, o primario solo se le regole non trovano nulla.
"""
from __future__ import annotations

import bisect
from datetime import datetime, timezone
from typing import Callable, Protocol

from sqlalchemy.orm import Session

from app.ai.errors import AiUnavailableError
from app.models import DictionaryUpload, Mention, MentionEnrichment
from dataclasses import replace

from app.reptech.core import tone as tn
from app.reptech.core.dictionaries import Topic
from app.reptech.core.labels import CLASS_VALUES, SENTIMENT_CLASSES, coherent_score
from app.reptech.core.sources import content_of
from app.reptech.core.llm_labeler import PROMPT_VERSION, Label, LabelItem, build_messages, parse_response
from app.reptech.core.topics_rules import NONE_TOPIC, RulesTopicClassifier
from app.reptech.dictionaries_store import topics_of
from app.reptech.enrich import _Versions


class ReptechClassifier(Protocol):
    version: str
    batch_size: int

    def classify(self, items: list[LabelItem], topics: list[Topic], *, db=None,
                 org_id: int | None = None) -> list[Label | None]: ...


def classifier_messages(items: list[LabelItem], topics: list[Topic]) -> list[dict]:
    """Messaggi di UNA chiamata del backend `llm` (testi mascherati): azione vera e stima del costo."""
    return build_messages([(i.source_type, i.text_masked) for i in items], topics)


class LiteLLMReptechClassifier:
    backend = "llm"

    def __init__(self, model: str | None = None, batch_size: int = 20, timeout: float = 120.0):
        self.model, self.batch_size, self.timeout = model, batch_size, timeout
        self.version = f"llm:{model or 'default'}@{PROMPT_VERSION}"

    def classify(self, items, topics, *, db=None, org_id=None):
        from app.ingest.ai.llm import complete  # lazy: nessuna rete nei test
        out = complete(classifier_messages(items, topics),
                       model=self.model, db=db, org_id=org_id, timeout=self.timeout)
        return parse_response(out, items, topics, self.version)


class FakeReptechClassifier:
    """Deterministico per i test: `fn(item) -> (sentiment, topics, interlocution)` oppure None (fallito)."""

    backend = "fake"

    def __init__(self, fn: Callable | None = None, batch_size: int = 20, version: str = "fake@0"):
        self.fn = fn or (lambda item: ("neutro", (), False))
        self.batch_size, self.version = batch_size, version
        self.seen: list[LabelItem] = []

    def classify(self, items, topics, *, db=None, org_id=None):
        self.seen += items
        out = []
        for it in items:
            r = self.fn(it)
            out.append(None if r is None else Label(it.uid, self.version, PROMPT_VERSION, r[0], None,
                                                    tuple(r[1]), r[2] if it.source_type == "post" else None))
        return out


class _TopicVersions:
    def __init__(self, db: Session, project_id: int):
        self.uploads = (db.query(DictionaryUpload)
                        .filter(DictionaryUpload.project_id == project_id, DictionaryUpload.kind == "tematico",
                                DictionaryUpload.status == "valid", DictionaryUpload.deleted_at.is_(None))
                        .order_by(DictionaryUpload.effective_from, DictionaryUpload.id).all())
        self._starts = [u.effective_from for u in self.uploads]
        self._cache: dict[int, tuple[list[Topic], RulesTopicClassifier]] = {}

    def for_date(self, d):
        if d is None:
            d = datetime.now(timezone.utc).date()
        if not self.uploads:
            return None, [], None
        i = max(0, bisect.bisect_right(self._starts, d) - 1)     # storico → prima versione
        up = self.uploads[i]
        if up.id not in self._cache:
            topics = topics_of(up)
            self._cache[up.id] = (topics, RulesTopicClassifier(topics))
        return up, *self._cache[up.id]


def _assign_topics(enr: MentionEnrichment, masked: str, published, topic_versions: "_TopicVersions") -> None:
    """Topic dalle regole del Dizionario Tematico sul testo MASCHERATO (il nome dell'ente, es.
    "Fintech Stella", non deve determinare il topic) + topic proposti dall'LLM come secondari
    (primario solo se le regole non trovano nulla)."""
    up, _, rules = topic_versions.for_date(published.date() if published else None)
    primary, evidence, rule_topics = NONE_TOPIC, [], []
    if rules is not None:
        primary, _, evidence = rules.classify(masked)
        rule_topics = rules.all_topics(masked)
    llm_topics = list((enr.model_versions or {}).get("llm_topics") or [])
    if primary == NONE_TOPIC and llm_topics:
        primary = llm_topics[0]
    enr.topic_primary = None if primary == NONE_TOPIC else primary
    enr.topics = list(dict.fromkeys(rule_topics + llm_topics))
    enr.topic_evidence = evidence
    enr.model_versions = {**(enr.model_versions or {}), "topics": f"rules@{up.id}" if up else None}


def apply_topic_rules(db: Session, project_id: int, batch: int = 1000) -> int:
    """Ricalcola i topic a regole di TUTTE le mention già classificate (costo: solo regex).
    Così un nuovo Dizionario Tematico, o una regola corretta, si applica anche allo storico
    senza ripagare l'LLM."""
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    base = (db.query(MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.sentiment_class.isnot(None)))
    last_id, n = 0, 0
    while True:
        chunk = (base.filter(MentionEnrichment.mention_id > last_id)
                 .order_by(MentionEnrichment.mention_id).limit(batch).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        for enr, text, published, title in chunk:
            text = content_of(title, text, enr.source_type)
            _, matcher, _ = ents.for_date(published.date() if published else None)
            masked = matcher.mask(text or "", enr.target_entity) if matcher else (text or "")
            _assign_topics(enr, masked, published, topic_versions)
            n += 1
        db.commit()
    return n


_REFINED_MARK = " · affinato dal tono: "


def apply_tone(db: Session, project_id: int, batch: int = 1000) -> int:
    """Ricalcola tono e affinamento del sentiment su TUTTI i post degli utenti già classificati
    (come i topic a regole): una regola nuova o corretta si applica anche allo storico, senza costo
    LLM. Si parte sempre dal sentiment ORIGINALE del modello (`sentiment_refined_from` se c'è); il
    tono proposto dall'LLM si conserva, il resto si ricalcola con le regole. Ritorna le righe cambiate."""
    ents = _Versions(db, project_id)
    base = (db.query(MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.source_type == "post",
                    MentionEnrichment.author_role == "utente", MentionEnrichment.sentiment_class.isnot(None)))
    last_id, changed = 0, 0
    while True:
        chunk = (base.filter(MentionEnrichment.mention_id > last_id)
                 .order_by(MentionEnrichment.mention_id).limit(batch).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        for enr, text, published, title in chunk:
            before = (enr.tone, enr.tone_confidence, enr.tone_source, enr.sentiment_class, enr.sentiment_refined_from)
            if (enr.tone_source or "").startswith("llm:") and enr.tone:
                tone = tn.ToneResult(enr.tone, enr.tone_confidence or 0.0, tuple(enr.tone_evidence or ()), enr.tone_source)
            else:
                text = content_of(title, text, enr.source_type) or ""
                _, matcher, _ = ents.for_date(published.date() if published else None)
                tone = tn.detect_tone(matcher.mask(text, enr.target_entity) if matcher else text)
            original = enr.sentiment_refined_from or enr.sentiment_class
            new, reason = tn.refine_sentiment(original, tone)
            rationale = (enr.sentiment_rationale or "").split(_REFINED_MARK)[0].removeprefix("affinato dal tono: ")
            if reason:
                rationale = f"{rationale}{_REFINED_MARK}{reason}" if rationale else f"affinato dal tono: {reason}"
            enr.sentiment_class = new
            enr.sentiment_score = coherent_score(new, CLASS_VALUES[SENTIMENT_CLASSES.index(new)], enr.source_type)
            enr.sentiment_rationale = rationale or None
            _set_tone(enr, tone, original if reason else None)
            if before != (enr.tone, enr.tone_confidence, enr.tone_source, enr.sentiment_class, enr.sentiment_refined_from):
                changed += 1
        db.commit()
    return changed


def _eligible(db: Session, project_id: int):
    """Mention da classificare: utenti (i post degli enti si contano, non si classificano) verso un
    ente, nel perimetro (non escluse), con testo."""
    return (db.query(MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id,
                    MentionEnrichment.target_entity.isnot(None),
                    MentionEnrichment.author_role == "utente",
                    MentionEnrichment.excluded_reason.is_(None),     # fuori perimetro: niente costo LLM
                    Mention.text.isnot(None)))


def _with_content(chunk):
    """(enrichment, testo analizzato, data) — per gli articoli il titolo entra nel testo."""
    return [(e, content_of(title, text, e.source_type), published) for e, text, published, title in chunk]


def chunk_items(chunk, ents, topic_versions) -> tuple[list[LabelItem], list]:
    """(items mascherati, topic del batch) di un blocco di righe: è ciò che il classificatore
    riceve. Stessa costruzione per la classificazione vera e per la stima del costo."""
    # il batch LLM condivide un dizionario tematico: si usa quello della prima riga, le regole
    # invece girano per riga con la versione in vigore alla sua data
    _, batch_topics, _ = topic_versions.for_date(chunk[0][2].date() if chunk[0][2] else None)
    items = []
    for enr, text, published in chunk:
        _, matcher, _ = ents.for_date(published.date() if published else None)
        masked = matcher.mask(text, enr.target_entity) if matcher else text
        items.append(LabelItem(str(enr.mention_id), enr.source_type, masked))
    return items, batch_topics


def _classify_chunk(db, chunk, classifier, ents, topic_versions, org_id):
    """(items, labels) per un blocco di righe: testo mascherato verso l'ente target."""
    items, batch_topics = chunk_items(chunk, ents, topic_versions)
    try:
        labels = classifier.classify(items, batch_topics, db=db, org_id=org_id)
    except AiUnavailableError:
        raise                      # AI spenta a metà: il chiamante si ferma pulito (non «falliti»)
    except Exception:  # noqa: BLE001 — errore del provider: batch ritentabile
        labels = [None] * len(items)
    return items, labels


def _stop(stats: dict, job: dict | None, exc: AiUnavailableError) -> None:
    """AI non più disponibile durante il job: si ferma pulito. Le righe già classificate restano,
    le altre restano da classificare (NON contate come fallite) e lo stato dice il perché."""
    stats["stopped"] = exc.code
    if job is not None:
        job["stop_reason"] = exc.code


def _score(lbl: Label, source_type: str) -> float:
    return coherent_score(lbl.sentiment, CLASS_VALUES[SENTIMENT_CLASSES.index(lbl.sentiment)], source_type)


def refine_with_tone(lbl: Label, masked: str | None, source_type: str, version: str | None):
    """(label col sentiment affinato dal tono, ToneResult|None, sentiment originale se cambiato)."""
    tone = tn.tone_for(lbl, masked, source_type, version)
    new, reason = tn.refine_sentiment(lbl.sentiment, tone)
    if reason is None:
        return lbl, tone, None
    why = f"{lbl.rationale}{_REFINED_MARK}{reason}" if lbl.rationale else f"affinato dal tono: {reason}"
    return replace(lbl, sentiment=new, rationale=why[:300]), tone, lbl.sentiment


TONE_FIELDS = ("tone", "tone_confidence", "tone_evidence", "tone_source", "sentiment_refined_from")


def _set_tone(enr, tone, refined_from: str | None) -> None:
    """Scrive il tono su una riga arricchita o su una predizione del registro (stessi campi)."""
    enr.tone = tone.tone if tone else None
    enr.tone_confidence = tone.confidence if tone else None
    enr.tone_evidence = list(tone.evidence) if tone else None
    enr.tone_source = tone.source if tone else None
    enr.sentiment_refined_from = refined_from


def _upsert_predictions(db: Session, project_id: int, model_id: int, rows: list[tuple]) -> None:
    """rows = (enrichment, label, tono, sentiment prima dell'affinamento) già validati."""
    from app.models import MentionPrediction
    ids = [r[0].mention_id for r in rows]
    existing = {p.mention_id: p for p in db.query(MentionPrediction)
                .filter(MentionPrediction.model_id == model_id, MentionPrediction.mention_id.in_(ids))}
    for enr, lbl, tone, refined_from in rows:
        p = existing.get(enr.mention_id)
        if p is None:
            p = MentionPrediction(project_id=project_id, mention_id=enr.mention_id, model_id=model_id)
            db.add(p)
        p.sentiment_class, p.sentiment_score = lbl.sentiment, _score(lbl, enr.source_type)
        p.sentiment_rationale = lbl.rationale
        p.is_interlocution = bool(lbl.interlocution) if enr.source_type == "post" else None
        p.llm_topics = list(lbl.topics)
        _set_tone(p, tone, refined_from)


def run_classification(db: Session, project_id: int, classifier: ReptechClassifier, *,
                       org_id: int | None = None, job: dict | None = None,
                       activate_if_none: bool = True) -> dict:
    """Classifica le mention con ente target e sentiment ancora assente (righe della dashboard) e
    registra il risultato anche come predizione del modello (registro, RF-IA-RETR-OBB-001).
    Batch fallito → righe lasciate NULL (ritentate al prossimo run). Ritorna {done, failed}."""
    from app.reptech import registry
    model = registry.register(db, project_id, classifier, activate_if_none=activate_if_none)
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    base = _eligible(db, project_id).filter(MentionEnrichment.sentiment_class.is_(None))
    stats = {"done": 0, "failed": 0}
    if job is not None:
        job["total"] = base.count()
        job["done"] = job["failed"] = 0
    last_id = 0
    while True:
        chunk = _with_content(base.filter(MentionEnrichment.mention_id > last_id)
                              .order_by(MentionEnrichment.mention_id).limit(classifier.batch_size).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        try:
            items, labels = _classify_chunk(db, chunk, classifier, ents, topic_versions, org_id)
        except AiUnavailableError as exc:
            _stop(stats, job, exc)
            break
        masked_by_id = {int(i.uid): i.text_masked for i in items}
        now = datetime.now(timezone.utc)
        ok = []
        for (enr, text, published), lbl in zip(chunk, labels):
            if lbl is None or lbl.sentiment not in SENTIMENT_CLASSES:
                stats["failed"] += 1
                continue
            lbl, tone, refined_from = refine_with_tone(lbl, masked_by_id[enr.mention_id], enr.source_type,
                                                       classifier.version)
            _set_tone(enr, tone, refined_from)
            enr.sentiment_class = lbl.sentiment
            enr.sentiment_score = _score(lbl, enr.source_type)
            enr.sentiment_rationale = lbl.rationale
            enr.is_interlocution = bool(lbl.interlocution) if enr.source_type == "post" else None
            enr.model_versions = {"sentiment": classifier.version, "llm_topics": list(lbl.topics)}
            _assign_topics(enr, masked_by_id[enr.mention_id], published, topic_versions)
            enr.classified_at = now
            ok.append((enr, lbl, tone, refined_from))
            stats["done"] += 1
        _upsert_predictions(db, project_id, model.id, ok)
        db.commit()
        if job is not None:
            job["done"], job["failed"] = stats["done"], stats["failed"]
    return stats


def prediction_targets(db: Session, project_id: int, model_id: int | None):
    """Righe da classificare con un modello del registro: le eleggibili senza una sua predizione
    (`model_id` None = modello non ancora registrato → tutte). Usata dal job e dalla stima."""
    from app.models import MentionPrediction
    base = _eligible(db, project_id)
    if model_id is None:
        return base
    has = (db.query(MentionPrediction.id).filter(MentionPrediction.model_id == model_id,
                                                  MentionPrediction.mention_id == MentionEnrichment.mention_id)
           .exists())
    return base.filter(~has)


def iter_target_chunks(base, batch_size: int):
    """Blocchi di `batch_size` righe (enrichment, contenuto, data) in ordine di mention_id —
    keyset, stessa paginazione del job vero e della stima."""
    last_id = 0
    while True:
        chunk = _with_content(base.filter(MentionEnrichment.mention_id > last_id)
                              .order_by(MentionEnrichment.mention_id).limit(batch_size).all())
        if not chunk:
            return
        last_id = chunk[-1][0].mention_id
        yield chunk


def classify_into_predictions(db: Session, project_id: int, classifier: ReptechClassifier, *,
                              org_id: int | None = None, job: dict | None = None) -> dict:
    """Classifica con un modello SENZA toccare la dashboard: solo predizioni (confronto tra
    modelli, retraining). Salta le righe che hanno già una predizione di questo modello."""
    from app.models import MentionPrediction
    from app.reptech import registry
    model = registry.register(db, project_id, classifier, activate_if_none=False)
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    base = prediction_targets(db, project_id, model.id)
    stats = {"done": 0, "failed": 0, "model_id": model.id}
    if job is not None:
        job["total"], job["done"], job["failed"] = base.count(), 0, 0
    for chunk in iter_target_chunks(base, classifier.batch_size):
        try:
            items, labels = _classify_chunk(db, chunk, classifier, ents, topic_versions, org_id)
        except AiUnavailableError as exc:
            _stop(stats, job, exc)
            break
        ok = [(enr, *refine_with_tone(lbl, it.text_masked, enr.source_type, classifier.version))
              for (enr, _, _), it, lbl in zip(chunk, items, labels)
              if lbl is not None and lbl.sentiment in SENTIMENT_CLASSES]
        stats["done"] += len(ok)
        stats["failed"] += len(chunk) - len(ok)
        _upsert_predictions(db, project_id, model.id, ok)
        db.commit()
        if job is not None:
            job["done"], job["failed"] = stats["done"], stats["failed"]
    return stats

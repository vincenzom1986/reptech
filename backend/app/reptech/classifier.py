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

from app.models import DictionaryUpload, Mention, MentionEnrichment
from app.reptech.core.dictionaries import Topic
from app.reptech.core.labels import CLASS_VALUES, SENTIMENT_CLASSES, coherent_score
from app.reptech.core.llm_labeler import PROMPT_VERSION, Label, LabelItem, build_messages, parse_response
from app.reptech.core.topics_rules import NONE_TOPIC, RulesTopicClassifier
from app.reptech.dictionaries_store import topics_of
from app.reptech.enrich import _Versions


class ReptechClassifier(Protocol):
    version: str
    batch_size: int

    def classify(self, items: list[LabelItem], topics: list[Topic], *, db=None,
                 org_id: int | None = None) -> list[Label | None]: ...


class LiteLLMReptechClassifier:
    def __init__(self, model: str | None = None, batch_size: int = 20, timeout: float = 120.0):
        self.model, self.batch_size, self.timeout = model, batch_size, timeout
        self.version = f"llm:{model or 'default'}@{PROMPT_VERSION}"

    def classify(self, items, topics, *, db=None, org_id=None):
        from app.ingest.ai.llm import complete  # lazy: nessuna rete nei test
        out = complete(build_messages([(i.source_type, i.text_masked) for i in items], topics),
                       model=self.model, db=db, org_id=org_id, timeout=self.timeout)
        return parse_response(out, items, topics, self.version)


class FakeReptechClassifier:
    """Deterministico per i test: `fn(item) -> (sentiment, topics, interlocution)` oppure None (fallito)."""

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


def get_reptech_classifier() -> ReptechClassifier:
    return LiteLLMReptechClassifier()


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
    base = (db.query(MentionEnrichment, Mention.text, Mention.published_at)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.sentiment_class.isnot(None)))
    last_id, n = 0, 0
    while True:
        chunk = (base.filter(MentionEnrichment.mention_id > last_id)
                 .order_by(MentionEnrichment.mention_id).limit(batch).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        for enr, text, published in chunk:
            _, matcher, _ = ents.for_date(published.date() if published else None)
            masked = matcher.mask(text or "", enr.target_entity) if matcher else (text or "")
            _assign_topics(enr, masked, published, topic_versions)
            n += 1
        db.commit()
    return n


def run_classification(db: Session, project_id: int, classifier: ReptechClassifier, *,
                       org_id: int | None = None, job: dict | None = None) -> dict:
    """Classifica le mention con ente target e sentiment ancora assente. Batch fallito → righe
    lasciate NULL (ritentate al prossimo run). Ritorna {done, failed}."""
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    base = (db.query(MentionEnrichment, Mention.text, Mention.published_at)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id,
                    MentionEnrichment.target_entity.isnot(None),
                    MentionEnrichment.author_role == "utente",     # i post degli enti si contano, non si classificano
                    MentionEnrichment.sentiment_class.is_(None),
                    MentionEnrichment.excluded_reason.is_(None),     # fuori perimetro: niente costo LLM
                    Mention.text.isnot(None)))
    stats = {"done": 0, "failed": 0}
    if job is not None:
        job["total"] = base.count()
        job["done"] = job["failed"] = 0
    last_id = 0
    while True:
        chunk = (base.filter(MentionEnrichment.mention_id > last_id)
                 .order_by(MentionEnrichment.mention_id).limit(classifier.batch_size).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        # il batch LLM condivide un dizionario tematico: si usa quello della prima riga, le regole
        # invece girano per riga con la versione in vigore alla sua data
        _, batch_topics, _ = topic_versions.for_date(chunk[0][2].date() if chunk[0][2] else None)
        items = []
        for enr, text, published in chunk:
            _, matcher, _ = ents.for_date(published.date() if published else None)
            masked = matcher.mask(text, enr.target_entity) if matcher else text
            items.append(LabelItem(str(enr.mention_id), enr.source_type, masked))
        masked_by_id = {int(i.uid): i.text_masked for i in items}
        try:
            labels = classifier.classify(items, batch_topics, db=db, org_id=org_id)
        except Exception:  # noqa: BLE001 — errore del provider: batch ritentabile
            labels = [None] * len(items)
        now = datetime.now(timezone.utc)
        for (enr, text, published), lbl in zip(chunk, labels):
            if lbl is None or lbl.sentiment not in SENTIMENT_CLASSES:
                stats["failed"] += 1
                continue
            raw = CLASS_VALUES[SENTIMENT_CLASSES.index(lbl.sentiment)]
            enr.sentiment_class = lbl.sentiment
            enr.sentiment_score = coherent_score(lbl.sentiment, raw, enr.source_type)
            enr.sentiment_rationale = lbl.rationale
            enr.is_interlocution = bool(lbl.interlocution) if enr.source_type == "post" else None
            enr.model_versions = {"sentiment": classifier.version, "llm_topics": list(lbl.topics)}
            _assign_topics(enr, masked_by_id[enr.mention_id], published, topic_versions)
            enr.classified_at = now
            stats["done"] += 1
        db.commit()
        if job is not None:
            job["done"], job["failed"] = stats["done"], stats["failed"]
    return stats

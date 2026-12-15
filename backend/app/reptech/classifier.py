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

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models import DictionaryUpload, Mention, MentionEnrichment, MentionEntity
from dataclasses import replace

from app.reptech.core import tone as tn
from app.reptech.core.dictionaries import Topic
from app.reptech.core.labels import SENTIMENT_CLASSES, keep_score, resolve_score
from app.reptech.core.sources import content_of
from app.reptech.core.llm_labeler import PROMPT_VERSION, Label, LabelItem, build_messages, parse_response
from app.reptech.core.topics_rules import NONE_TOPIC, RulesTopicClassifier
from app.reptech.dictionaries_store import topics_of
from app.reptech.enrich import _Versions
from app.reptech.pairs import copy_eval


class ReptechClassifier(Protocol):
    version: str
    batch_size: int

    def classify(self, items: list[LabelItem], topics: list[Topic], *, db=None,
                 org_id: int | None = None) -> list[Label | None]: ...


class LiteLLMReptechClassifier:
    backend = "llm"

    def __init__(self, model: str | None = None, batch_size: int = 20, timeout: float = 120.0):
        self.model, self.batch_size, self.timeout = model, batch_size, timeout
        self.version = f"llm:{model or 'default'}@{PROMPT_VERSION}"

    def classify(self, items, topics, *, db=None, org_id=None):
        from app.ingest.ai.llm import complete  # lazy: nessuna rete nei test
        out = complete(build_messages([(i.source_type, i.text_masked) for i in items], topics),
                       model=self.model, db=db, org_id=org_id, timeout=self.timeout)
        return parse_response(out, items, topics, self.version)


class FakeReptechClassifier:
    """Deterministico per i test: `fn(item) -> (sentiment, topics, interlocution)` oppure None (fallito).
    Facoltativi, in coda: lo score proposto e le probabilità delle cinque classi."""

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
            out.append(None if r is None else Label(
                it.uid, self.version, PROMPT_VERSION, r[0], None, tuple(r[1]),
                r[2] if it.source_type == "post" else None, score=r[3] if len(r) > 3 else None,
                probs=tuple(r[4]) if len(r) > 4 and r[4] is not None else None))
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


def _principal():
    """Condizione SQL «coppia dell'ente principale» (D2): `is_target` vero e stesso ente del contenuto."""
    return and_(MentionEntity.is_target.is_(True), MentionEntity.entity_key == MentionEnrichment.target_entity)


def _evaluated(db: Session, project_id: int, filters, batch: int):
    """Righe già classificate da ricalcolare con le regole, a blocchi, come
    (riga, enrichment, ente, testo, data, titolo, principale):
    - le coppie valutate (`riga` è la `MentionEntity`, l'ente è quello della coppia);
    - i contenuti classificati senza coppia principale valutata (`riga` è l'enrichment stesso, ente =
      `target_entity`): dati scritti fuori dallo stadio degli enti, trattati come prima delle coppie.
    Dopo ogni blocco si fa commit."""
    pairs = (db.query(MentionEntity, MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
             .join(MentionEnrichment, MentionEnrichment.mention_id == MentionEntity.mention_id)
             .join(Mention, Mention.id == MentionEntity.mention_id)
             .filter(MentionEntity.project_id == project_id, MentionEntity.sentiment_class.isnot(None), *filters))
    last_id = 0
    while True:
        chunk = pairs.filter(MentionEntity.id > last_id).order_by(MentionEntity.id).limit(batch).all()
        if not chunk:
            break
        last_id = chunk[-1][0].id
        for pair, enr, text, published, title in chunk:
            yield (pair, enr, pair.entity_key, text, published, title,
                   bool(pair.is_target) and pair.entity_key == enr.target_entity)
        db.commit()
    has_principal = (db.query(MentionEntity.id)
                     .filter(MentionEntity.mention_id == MentionEnrichment.mention_id, _principal(),
                             MentionEntity.sentiment_class.isnot(None)).exists())
    legacy = (db.query(MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
              .join(Mention, Mention.id == MentionEnrichment.mention_id)
              .filter(MentionEnrichment.project_id == project_id, MentionEnrichment.sentiment_class.isnot(None),
                      ~has_principal, *filters))
    last_id = 0
    while True:
        chunk = (legacy.filter(MentionEnrichment.mention_id > last_id)
                 .order_by(MentionEnrichment.mention_id).limit(batch).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        for enr, text, published, title in chunk:
            yield enr, enr, enr.target_entity, text, published, title, False
        db.commit()


def _masked(ents: "_Versions", text: str | None, published, entity_key: str | None) -> str:
    """Testo mascherato verso `entity_key` con il Dizionario Enti in vigore alla data."""
    _, matcher, _ = ents.for_date(published.date() if published else None)
    return matcher.mask(text or "", entity_key) if matcher else (text or "")


def apply_topic_rules(db: Session, project_id: int, batch: int = 1000) -> int:
    """Ricalcola i topic a regole di TUTTE le valutazioni già fatte (costo: solo regex), una per
    coppia contenuto + ente con il testo mascherato verso l'ente della coppia; la coppia principale si
    copia sul contenuto (D2). Così un nuovo Dizionario Tematico, o una regola corretta, si applica
    anche allo storico senza ripagare l'LLM. Ritorna le righe ricalcolate."""
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    n = 0
    for row, enr, key, text, published, title, principal in _evaluated(db, project_id, (), batch):
        _assign_topics(row, _masked(ents, content_of(title, text, enr.source_type), published, key),
                       published, topic_versions)
        if principal:
            copy_eval(row, enr)
        n += 1
    return n


_REFINED_MARK = " · affinato dal tono: "


def apply_tone(db: Session, project_id: int, batch: int = 1000) -> int:
    """Ricalcola tono e affinamento del sentiment su TUTTI i post degli utenti già classificati
    (come i topic a regole), una valutazione per coppia contenuto + ente con il testo mascherato verso
    l'ente della coppia; la coppia principale si copia sul contenuto (D2). Una regola nuova o corretta
    si applica anche allo storico, senza costo LLM. Si parte sempre dal sentiment ORIGINALE del
    modello (`sentiment_refined_from` se c'è); il tono proposto dall'LLM si conserva, il resto si
    ricalcola con le regole. Lo score già salvato resta e viene riportato nell'intervallo della classe
    (`keep_score`). Ritorna le righe cambiate."""
    ents = _Versions(db, project_id)
    users_posts = (MentionEnrichment.source_type == "post", MentionEnrichment.author_role == "utente")
    changed = 0
    for row, enr, key, text, published, title, principal in _evaluated(db, project_id, users_posts, batch):
        before = (row.tone, row.tone_confidence, row.tone_source, row.sentiment_class, row.sentiment_refined_from)
        if (row.tone_source or "").startswith("llm:") and row.tone:
            tone = tn.ToneResult(row.tone, row.tone_confidence or 0.0, tuple(row.tone_evidence or ()), row.tone_source)
        else:
            tone = tn.detect_tone(_masked(ents, content_of(title, text, enr.source_type), published, key))
        original = row.sentiment_refined_from or row.sentiment_class
        new, reason = tn.refine_sentiment(original, tone)
        rationale = (row.sentiment_rationale or "").split(_REFINED_MARK)[0].removeprefix("affinato dal tono: ")
        if reason:
            rationale = f"{rationale}{_REFINED_MARK}{reason}" if rationale else f"affinato dal tono: {reason}"
        row.sentiment_class = new
        # lo score salvato segue la classe corretta senza perdere il metodo d'origine
        row.sentiment_score, row.sentiment_score_method = keep_score(
            new, enr.source_type, row.sentiment_score, row.sentiment_score_method)
        row.sentiment_rationale = rationale or None
        _set_tone(row, tone, original if reason else None)
        if principal:
            copy_eval(row, enr)
        if before != (row.tone, row.tone_confidence, row.tone_source, row.sentiment_class, row.sentiment_refined_from):
            changed += 1
    return changed


def _user_content_filters():
    """Contenuti da classificare: utenti (i post degli enti si contano, non si classificano, D6) verso
    un ente, nel perimetro (non esclusi), con testo."""
    return (MentionEnrichment.target_entity.isnot(None),
            MentionEnrichment.author_role == "utente",
            MentionEnrichment.excluded_reason.is_(None),     # fuori perimetro: niente costo LLM
            Mention.text.isnot(None))


def _eligible(db: Session, project_id: int):
    """Contenuti da classificare per l'ente principale (predizioni del registro, D10)."""
    return (db.query(MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
            .join(Mention, Mention.id == MentionEnrichment.mention_id)
            .filter(MentionEnrichment.project_id == project_id, *_user_content_filters()))


def _backlog_filters():
    """Condizioni SQL delle coppie arretrate (D5, D15): contenuto già classificato
    (`MentionEnrichment.classified_at` non vuoto), né spam né duplicato, come le righe che
    `analytics.fetch_rows` mostra per i contenuti degli utenti. Per i contenuti nuovi la
    classificazione ordinaria non guarda spam e duplicati (comportamento di sempre)."""
    return (MentionEnrichment.classified_at.isnot(None), Mention.spam.isnot(True),
            Mention.is_duplicate.isnot(True))


def _pairs_to_classify(db: Session, project_id: int, *, backlog: bool = False):
    """Coppie contenuto + ente da valutare (I4): contenuti di `_user_content_filters` e coppia con
    `classified_at` vuoto. La coppia principale di un contenuto che ha già un giudizio non si
    rifà: è il caso di dati scritti fuori dallo stadio degli enti, che restano come prima.

    Senza `backlog` solo le coppie dei contenuti non ancora classificati (tutte le loro coppie): è il
    lavoro ordinario degli avvii automatici. Con `backlog` (solo «Ricalcola», D15) anche le coppie
    arretrate dei contenuti già classificati (`_backlog_filters`), per esempio le coppie non
    principali dopo la migrazione o dopo `registry.activate`: sono quelle che conta
    `params.pending_evaluations`."""
    q = (db.query(MentionEntity, MentionEnrichment, Mention.text, Mention.published_at, Mention.title)
         .join(MentionEnrichment, MentionEnrichment.mention_id == MentionEntity.mention_id)
         .join(Mention, Mention.id == MentionEntity.mention_id)
         .filter(MentionEntity.project_id == project_id, MentionEntity.classified_at.is_(None),
                 ~and_(_principal(), MentionEnrichment.sentiment_class.isnot(None)),
                 *_user_content_filters()))
    fresh = MentionEnrichment.classified_at.is_(None)
    return q.filter(or_(fresh, and_(*_backlog_filters())) if backlog else fresh)


def _contents_without_principal(db: Session, project_id: int):
    """Contenuti senza giudizio e senza coppia dell'ente principale (dati scritti fuori dallo stadio
    degli enti): si classificano sul contenuto, come prima delle coppie."""
    has_principal = (db.query(MentionEntity.id)
                     .filter(MentionEntity.mention_id == MentionEnrichment.mention_id, _principal()).exists())
    return _eligible(db, project_id).filter(MentionEnrichment.sentiment_class.is_(None), ~has_principal)


def _with_content(chunk):
    """(enrichment, testo analizzato, data) — per gli articoli il titolo entra nel testo."""
    return [(e, content_of(title, text, e.source_type), published) for e, text, published, title in chunk]


def _classify_chunk(db, chunk, classifier, ents, topic_versions, org_id):
    """(items, labels) per un blocco di unità (uid, enrichment, ente, testo, data): testo mascherato
    verso l'ente dell'unità (l'ente della coppia, o l'ente principale)."""
    # il batch LLM condivide un dizionario tematico: si usa quello della prima riga, le regole
    # invece girano per riga con la versione in vigore alla sua data
    _, batch_topics, _ = topic_versions.for_date(chunk[0][4].date() if chunk[0][4] else None)
    items = [LabelItem(str(uid), enr.source_type, _masked(ents, text, published, key))
             for uid, enr, key, text, published in chunk]
    try:
        labels = classifier.classify(items, batch_topics, db=db, org_id=org_id)
    except Exception:  # noqa: BLE001 — errore del provider: batch ritentabile
        labels = [None] * len(items)
    return items, labels


def _score(lbl: Label, source_type: str) -> tuple[float, str]:
    """(score, metodo) dell'etichetta: valore atteso sulle probabilità, score proposto dal modello o
    valore fisso della classe, sempre dentro l'intervallo della classe (RF-SOCIAL-OBB-010)."""
    return resolve_score(lbl.sentiment, source_type, proposed=getattr(lbl, "score", None),
                         probs=getattr(lbl, "probs", None))


def refine_with_tone(lbl: Label, masked: str | None, source_type: str, version: str | None):
    """(label col sentiment affinato dal tono, ToneResult|None, sentiment originale se cambiato).

    Score proposto e probabilità restano sull'etichetta: `_score` li riporta nell'intervallo della
    classe corretta, con il metodo d'origine."""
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
        p.sentiment_class = lbl.sentiment
        p.sentiment_score, p.sentiment_score_method = _score(lbl, enr.source_type)
        p.sentiment_rationale = lbl.rationale
        p.is_interlocution = bool(lbl.interlocution) if enr.source_type == "post" else None
        p.llm_topics = list(lbl.topics)
        _set_tone(p, tone, refined_from)


def _write_label(row, lbl: Label, masked: str, source_type: str, published, version: str,
                 topic_versions: "_TopicVersions", now) -> tuple:
    """Scrive l'esito su una coppia (o su un contenuto senza coppie). Ritorna (label affinata, tono,
    sentiment prima dell'affinamento) per il registro."""
    lbl, tone, refined_from = refine_with_tone(lbl, masked, source_type, version)
    _set_tone(row, tone, refined_from)
    row.sentiment_class = lbl.sentiment
    row.sentiment_score, row.sentiment_score_method = _score(lbl, source_type)
    row.sentiment_rationale = lbl.rationale
    row.is_interlocution = bool(lbl.interlocution) if source_type == "post" else None
    row.model_versions = {"sentiment": version, "llm_topics": list(lbl.topics)}
    _assign_topics(row, masked, published, topic_versions)
    row.classified_at = now
    return lbl, tone, refined_from


def run_classification(db: Session, project_id: int, classifier: ReptechClassifier, *,
                       org_id: int | None = None, job: dict | None = None,
                       activate_if_none: bool = True, backlog: bool = False) -> dict:
    """Classifica le coppie contenuto + ente ancora da valutare (I4), ciascuna con il testo mascherato
    verso il proprio ente. L'esito si scrive sulla coppia; quella dell'ente principale si copia sul
    contenuto (D2) e si registra come predizione del modello (registro, RF-IA-RETR-OBB-001, D10).
    Batch fallito → coppie lasciate da valutare (ritentate al prossimo run). Ritorna {done, failed};
    `job["total"]` conta le valutazioni da fare. `backlog` vero solo da «Ricalcola» (D15): anche le
    coppie arretrate dei contenuti già classificati (`_pairs_to_classify`)."""
    from app.reptech import registry
    model = registry.register(db, project_id, classifier, activate_if_none=activate_if_none)
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    pairs = _pairs_to_classify(db, project_id, backlog=backlog)
    legacy = _contents_without_principal(db, project_id)
    stats = {"done": 0, "failed": 0}
    if job is not None:
        job["total"] = pairs.count() + legacy.count()
        job["done"] = job["failed"] = 0

    def run(units):
        """units: (riga da scrivere, enrichment, ente, testo, data, principale)."""
        # uid: id della coppia, o del contenuto se la riga è il contenuto stesso
        items, labels = _classify_chunk(db, [(enr.mention_id if row is enr else row.id, enr, key, text, published)
                                             for row, enr, key, text, published, _ in units],
                                        classifier, ents, topic_versions, org_id)
        now = datetime.now(timezone.utc)
        ok = []
        for (row, enr, _, _, published, principal), item, lbl in zip(units, items, labels):
            if lbl is None or lbl.sentiment not in SENTIMENT_CLASSES:
                stats["failed"] += 1
                continue
            out = _write_label(row, lbl, item.text_masked, enr.source_type, published, classifier.version,
                               topic_versions, now)
            if principal:
                if row is not enr:
                    copy_eval(row, enr)
                ok.append((enr, *out))
            stats["done"] += 1
        _upsert_predictions(db, project_id, model.id, ok)
        db.commit()
        if job is not None:
            job["done"], job["failed"] = stats["done"], stats["failed"]

    last_id = 0
    while True:
        chunk = pairs.filter(MentionEntity.id > last_id).order_by(MentionEntity.id).limit(classifier.batch_size).all()
        if not chunk:
            break
        last_id = chunk[-1][0].id
        run([(pair, enr, pair.entity_key, content_of(title, text, enr.source_type), published,
              bool(pair.is_target) and pair.entity_key == enr.target_entity)
             for pair, enr, text, published, title in chunk])
    last_id = 0
    while True:
        chunk = _with_content(legacy.filter(MentionEnrichment.mention_id > last_id)
                              .order_by(MentionEnrichment.mention_id).limit(classifier.batch_size).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        run([(enr, enr, enr.target_entity, text, published, True) for enr, text, published in chunk])
    return stats


def classify_into_predictions(db: Session, project_id: int, classifier: ReptechClassifier, *,
                              org_id: int | None = None, job: dict | None = None) -> dict:
    """Classifica con un modello SENZA toccare la dashboard: solo predizioni (confronto tra
    modelli, retraining). Salta le righe che hanno già una predizione di questo modello."""
    from app.models import MentionPrediction
    from app.reptech import registry
    model = registry.register(db, project_id, classifier, activate_if_none=False)
    ents = _Versions(db, project_id)
    topic_versions = _TopicVersions(db, project_id)
    has = (db.query(MentionPrediction.id).filter(MentionPrediction.model_id == model.id,
                                                  MentionPrediction.mention_id == MentionEnrichment.mention_id)
           .exists())
    base = _eligible(db, project_id).filter(~has)
    stats = {"done": 0, "failed": 0, "model_id": model.id}
    if job is not None:
        job["total"], job["done"], job["failed"] = base.count(), 0, 0
    last_id = 0
    while True:
        chunk = _with_content(base.filter(MentionEnrichment.mention_id > last_id)
                              .order_by(MentionEnrichment.mention_id).limit(classifier.batch_size).all())
        if not chunk:
            break
        last_id = chunk[-1][0].mention_id
        items, labels = _classify_chunk(db, [(enr.mention_id, enr, enr.target_entity, text, published)
                                             for enr, text, published in chunk],
                                        classifier, ents, topic_versions, org_id)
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

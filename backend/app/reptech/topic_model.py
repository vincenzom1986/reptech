"""Topic generali non supervisionati (RF-NEWS-OBB-003, RF-SOCIAL-OBB-00x "argomenti generali").

Il fit gira nel worker ML (`python -m app.reptech.worker`, immagine con torch/BERTopic): il backend
web si limita ad ACCODARE una run (`topic_model_run`), il worker la reclama, costruisce i testi
mascherati verso l'ente (il nome dell'ente non deve generare un cluster), addestra un modello per
fonte (articoli, post degli utenti) sull'intero dataset IN UNA PASSATA (a lotti gli id dei cluster
non sarebbero coerenti) e salva cluster + assegnazioni. È attiva l'ultima run riuscita.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable, Protocol

from sqlalchemy.orm import Session

from app.models import GeneralTopic, Mention, MentionEnrichment, TopicModelRun

logger = logging.getLogger(__name__)

SCOPES = ("news", "post")
MIN_DOCS = 20                 # sotto questa soglia la fonte non si modella (cluster non significativi)
MAX_CHARS = 2000              # testo per documento (titolo + inizio del corpo)
N_KEYWORDS = 10
_MASKS = ("[ENTE_TARGET]", "[ENTE_ALTRO]")
# oltre alle stopword generali: articoli/preposizioni elisi ("dall'app" → "dall") e verbi di servizio
EXTRA_STOPWORDS = frozenset("""
dall dell nell sull all coll quest quell dev nessun qualcun
sto sta stai stiamo stanno faccio fare fatto posso puoi può possono devo deve abbia abbiamo
ieri oggi domani ancora sempre già tre due uno
""".split())


class TopicModeler(Protocol):
    version: str

    def fit(self, docs: list[str]) -> tuple[list[int | None], dict[int, list[str]]]:
        """(cluster per documento — None = non assegnato, parole rappresentative per cluster)."""
        ...


class FakeTopicModeler:
    """Deterministico per i test: `fn(doc) -> id | None`; parole = token più frequenti del cluster."""

    def __init__(self, fn: Callable[[str], int | None] | None = None, version: str = "fake-topics@0"):
        self.fn = fn or (lambda d: 0)
        self.version = version
        self.calls: list[int] = []

    def fit(self, docs):
        from collections import Counter
        self.calls.append(len(docs))
        assign = [self.fn(d) for d in docs]
        words: dict[int, Counter] = {}
        for d, t in zip(docs, assign):
            if t is not None:
                words.setdefault(t, Counter()).update(w for w in d.lower().split() if len(w) > 3)
        return assign, {t: [w for w, _ in c.most_common(N_KEYWORDS)] for t, c in words.items()}


class BERTopicModeler:
    """BERTopic (UMAP + HDBSCAN + c-TF-IDF). `embedding="tfidf"` = embedding TF-IDF+SVD senza
    download (ambienti isolati); altrimenti un modello sentence-transformers."""

    def __init__(self, embedding: str | None = None, *, min_topic_size: int = 10, seed: int = 42):
        from app.config import settings
        self.embedding = embedding or settings.topic_embedding
        self.min_topic_size = min_topic_size
        self.seed = seed
        self.version = f"bertopic:{self.embedding}"

    def _embed(self, docs):
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize
        x = TfidfVectorizer(min_df=2, sublinear_tf=True).fit_transform(docs)
        k = max(2, min(100, x.shape[0] - 1, x.shape[1] - 1))
        return normalize(TruncatedSVD(n_components=k, random_state=self.seed).fit_transform(x))

    def fit(self, docs):
        from bertopic import BERTopic
        from hdbscan import HDBSCAN
        from sklearn.feature_extraction.text import CountVectorizer
        from umap import UMAP

        from app.metrics.insights import STOPWORDS

        n = len(docs)
        size = max(3, min(self.min_topic_size, n // 10))
        vectorizer = CountVectorizer(stop_words=sorted(set(STOPWORDS) | EXTRA_STOPWORDS), token_pattern=r"(?u)\b[^\W\d_]{3,}\b",
                                     lowercase=True)   # c-TF-IDF: i documenti sono i cluster → niente min_df
        umap = UMAP(n_neighbors=max(2, min(15, n - 1)), n_components=5, min_dist=0.0, metric="cosine",
                    random_state=self.seed)
        hdb = HDBSCAN(min_cluster_size=size, metric="euclidean", cluster_selection_method="eom",
                      prediction_data=True)
        tfidf = self.embedding == "tfidf"
        # nr_topics="auto": fonde i cluster troppo simili (HDBSCAN tende a frammentare testi ripetitivi)
        model = BERTopic(embedding_model=None if tfidf else self.embedding, vectorizer_model=vectorizer,
                         umap_model=umap, hdbscan_model=hdb, language="multilingual", nr_topics="auto")
        topics, _ = model.fit_transform(docs, embeddings=self._embed(docs) if tfidf else None)
        # get_topic riempie con stringhe vuote quando il cluster ha meno di 10 parole distintive
        words = {int(t): [w for w, _ in (model.get_topic(t) or []) if w][:N_KEYWORDS] for t in set(topics) if t != -1}
        return [None if t == -1 else int(t) for t in topics], words


def get_topic_modeler() -> TopicModeler:
    return BERTopicModeler()


# --- coda -----------------------------------------------------------------------------------

def _now():
    return datetime.now(timezone.utc)


def enqueue_run(db: Session, project_id: int, requested_by: str | None = None) -> TopicModelRun:
    """Accoda una run; se ce n'è già una in coda per il progetto si riusa quella."""
    run = (db.query(TopicModelRun).filter(TopicModelRun.project_id == project_id, TopicModelRun.status == "queued")
           .order_by(TopicModelRun.id).first())
    if run is None:
        run = TopicModelRun(project_id=project_id, status="queued", requested_by=requested_by)
        db.add(run)
        db.commit()
    return run


def claim_next_run(db: Session) -> TopicModelRun | None:
    """Reclama la prima run in coda (FOR UPDATE SKIP LOCKED su Postgres: più worker non si pestano)."""
    run = (db.query(TopicModelRun).filter(TopicModelRun.status == "queued").order_by(TopicModelRun.id)
           .with_for_update(skip_locked=True).first())
    if run is None:
        db.rollback()
        return None
    run.status, run.started_at = "running", _now()
    db.commit()
    return run


def requeue_stale(db: Session) -> int:
    """All'avvio del worker: le run rimaste `running` (worker interrotto) tornano in coda."""
    n = (db.query(TopicModelRun).filter(TopicModelRun.status == "running")
         .update({TopicModelRun.status: "queued", TopicModelRun.started_at: None}, synchronize_session=False))
    db.commit()
    return n


def latest_run(db: Session, project_id: int) -> TopicModelRun | None:
    return (db.query(TopicModelRun).filter(TopicModelRun.project_id == project_id)
            .order_by(TopicModelRun.id.desc()).first())


def active_run(db: Session, project_id: int) -> TopicModelRun | None:
    return (db.query(TopicModelRun).filter(TopicModelRun.project_id == project_id, TopicModelRun.status == "done")
            .order_by(TopicModelRun.id.desc()).first())


def general_topics(db: Session, project_id: int) -> dict[str, dict[int, dict]]:
    """{scope: {topic_id: {label, keywords, size}}} dell'ultima run riuscita."""
    run = active_run(db, project_id)
    out: dict[str, dict[int, dict]] = {s: {} for s in SCOPES}
    if run is None:
        return out
    for g in db.query(GeneralTopic).filter(GeneralTopic.run_id == run.id):
        out[g.scope][g.topic_id] = {"label": g.label, "keywords": g.keywords or [], "size": g.size}
    return out


# --- esecuzione -----------------------------------------------------------------------------

def strip_masks(text: str) -> str:
    for m in _MASKS:
        text = text.replace(m, " ")
    return " ".join(text.split())


def build_docs(db: Session, project_id: int) -> dict[str, list[tuple[int, str]]]:
    """(mention_id, testo mascherato) per fonte: articoli e post degli UTENTI nel perimetro."""
    from app.reptech.enrich import _Versions

    versions = _Versions(db, project_id)
    E, M = MentionEnrichment, Mention
    q = (db.query(E.mention_id, E.source_type, E.target_entity, M.title, M.text, M.published_at)
         .join(M, M.id == E.mention_id)
         .filter(E.project_id == project_id, E.target_entity.isnot(None), E.excluded_reason.is_(None),
                 E.author_role == "utente", M.spam.isnot(True))
         .order_by(E.mention_id))
    out: dict[str, list[tuple[int, str]]] = {s: [] for s in SCOPES}
    for mid, src, target, title, text, published in q.yield_per(1000):
        body = " ".join(x for x in (title, text) if x)[:MAX_CHARS]
        _, matcher, _ = versions.for_date(published.date() if published else None)
        doc = strip_masks(matcher.mask(body, target) if matcher else body)
        if doc and src in out:
            out[src].append((mid, doc))
    return out


def _label(words: list[str]) -> str:
    return " · ".join(words[:3]) if words else "(senza parole chiave)"


def merge_same_label(assign: list[int | None], words: dict[int, list[str]]) -> tuple[list[int | None], dict[int, list[str]]]:
    """Cluster con la stessa etichetta (stesse 3 parole più rappresentative) sono lo stesso argomento
    per chi legge la dashboard: si fondono nell'id più piccolo."""
    canon: dict[str, int] = {}
    remap: dict[int, int] = {}
    for t in sorted(words):
        remap[t] = canon.setdefault(_label(words[t]), t)
    return ([None if a is None else remap.get(a, a) for a in assign],
            {t: w for t, w in words.items() if remap[t] == t})


def quality_metrics(words: dict[int, list[str]], docs: list[str]) -> dict:
    """Coherence (NPMI, UMass) e diversity dei topic sul corpus della run (RF-IA-MON-OBB-004):
    stesse funzioni della valutazione RDI. La scala di coherence usata dalla Banca non è nota:
    si riporta il valore grezzo più la mappatura provvisoria in %."""
    from app.reptech.core import metrics as M
    from app.reptech.core.text import tokenize
    topics = [w for _, w in sorted(words.items()) if w]
    if len(topics) < 2:
        return {"n_topics": len(topics)}
    toks = [tokenize(d) for d in docs]
    npmi, umass = M.coherence_npmi(topics, toks), M.coherence_umass(topics, toks)
    return {"n_topics": len(topics), "diversity_pct": round(M.topic_diversity(topics), 1),
            "coherence_npmi": round(npmi, 3), "coherence_umass": round(umass, 3),
            "coherence_npmi_pct": (lambda v: None if v is None else round(v, 1))(M.to_percent_coherence(npmi, "npmi"))}


def process_run(db: Session, run: TopicModelRun, modeler: TopicModeler) -> TopicModelRun:
    """Addestra i modelli per fonte e salva cluster e assegnazioni; errore → run `failed`."""
    project_id = run.project_id
    try:
        docs = build_docs(db, project_id)
        results: dict[str, tuple[list[int], list[int | None], dict[int, list[str]]]] = {}
        for scope in SCOPES:
            items = docs[scope]
            if len(items) < MIN_DOCS:
                continue
            assign, words = merge_same_label(*modeler.fit([d for _, d in items]))
            results[scope] = ([mid for mid, _ in items], assign, words)
        # scrittura: prima i cluster, poi le assegnazioni (quelle della run precedente si azzerano)
        for scope, (_, assign, words) in results.items():
            sizes: dict[int, int] = {}
            for t in assign:
                if t is not None:
                    sizes[t] = sizes.get(t, 0) + 1
            for t in sorted(sizes):
                w = words.get(t, [])
                db.add(GeneralTopic(project_id=project_id, run_id=run.id, scope=scope, topic_id=t,
                                    label=_label(w), keywords=w, size=sizes[t]))
        (db.query(MentionEnrichment).filter(MentionEnrichment.project_id == project_id)
         .update({MentionEnrichment.topic_general: None}, synchronize_session=False))
        for scope, (ids, assign, _) in results.items():
            by_topic: dict[int, list[int]] = {}
            for mid, t in zip(ids, assign):
                if t is not None:
                    by_topic.setdefault(t, []).append(mid)
            for t, mids in by_topic.items():
                for i in range(0, len(mids), 1000):
                    (db.query(MentionEnrichment).filter(MentionEnrichment.mention_id.in_(mids[i:i + 1000]))
                     .update({MentionEnrichment.topic_general: t}, synchronize_session=False))
        run.status, run.finished_at = "done", _now()
        run.model_version = modeler.version
        run.n_docs = {s: len(docs[s]) for s in SCOPES}
        run.params = {"min_docs": MIN_DOCS, "max_chars": MAX_CHARS,
                      "metrics": {scope: quality_metrics(words, [d for _, d in docs[scope]])
                                  for scope, (_, _, words) in results.items()}}
        db.commit()
    except Exception as exc:  # noqa: BLE001 — la run fallita resta tracciata, il worker prosegue
        logger.exception("topic model: run %s fallita", run.id)
        db.rollback()
        run = db.get(TopicModelRun, run.id)
        run.status, run.finished_at, run.error = "failed", _now(), str(exc)[:500]
        db.commit()
    finally:
        from app.reptech.pipeline import _clear_caches
        _clear_caches()
    return run

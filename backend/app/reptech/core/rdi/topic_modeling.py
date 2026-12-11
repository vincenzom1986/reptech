"""Task 3 — Topic Modeling sul corpus del dataset di test (§5; consentito dal §2, senza etichette).

Metodo principale: BERTopic (embedding di frase → UMAP → HDBSCAN → c-TF-IDF), seed fisso.
Ripiego: NMF su TF-IDF (solo scikit-learn), stesso formato d'uscita.

Regole del §5 applicate qui:
- le parole chiave sono le prime 10 della rappresentazione c-TF-IDF (o dei pesi NMF), in ordine
  di rilevanza, senza duplicati e senza aggiunte;
- una sola assegnazione per post; per NMF il topic dominante è l'argmax dei pesi (regola
  dichiarata); -1 = outlier di HDBSCAN (o documento senza parole utili per NMF);
- id interi contigui 0..k-1, in ordine di numerosità decrescente;
- il nome è costruito in modo deterministico dalle prime parole (un LLM può proporne uno più
  leggibile partendo SOLO da quelle parole: `name_topics`).
Configurazione scelta tra poche alternative con i punti di coerenza e diversità (tabelle gara).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from app.reptech.core import metrics as CM
from app.reptech.core import points as P
from app.reptech.core.text import tokenize

N_WORDS = 10
EXTRA_STOPWORDS = frozenset("""
dall dell nell sull all coll quest quell dev nessun qualcun qualcuno
sto sta stai stiamo stanno faccio fare fatto posso puoi può possono devo deve abbia abbiamo
ieri oggi domani ancora sempre già tre due uno così anche però invece perché quindi
""".split())


@dataclass
class TopicModel:
    method: str
    params: dict
    assignments: list[int]                 # per documento: id topic o -1
    words: dict[int, list[str]]            # id → parole (≤10) in ordine di rilevanza
    names: dict[int, str]
    quality: dict = field(default_factory=dict)
    points: float = 0.0
    rule: str = ""

    @property
    def n_topics(self) -> int:
        return len(self.words)

    def rows(self) -> list[tuple[int, str, list[str]]]:
        return [(t, self.names[t], self.words[t]) for t in sorted(self.words)]


def stopwords() -> list[str]:
    from app.metrics.insights import STOPWORDS
    from app.reptech.core.text import STOPWORDS_IT
    return sorted(set(STOPWORDS) | set(STOPWORDS_IT) | EXTRA_STOPWORDS)


def default_name(words: Sequence[str]) -> str:
    return ", ".join(w.capitalize() if i == 0 else w for i, w in enumerate(words[:3])) or "(senza parole)"


def quality(words: dict[int, list[str]], docs: Sequence[str]) -> dict:
    """Coherence (C_v se gensim è disponibile, NPMI sempre) e diversity sulle top-10."""
    topics = [w for _, w in sorted(words.items()) if len(w) >= 2]
    if len(topics) < 2:
        return {"n_topics": len(topics), "coherence_pct": 0.0, "diversity_pct": 0.0}
    toks = [tokenize(d) for d in docs]
    npmi = CM.coherence_npmi(topics, toks)
    out = {"n_topics": len(topics), "diversity_pct": CM.topic_diversity(topics, top_k=N_WORDS),
           "coherence_npmi": npmi, "coherence_umass": CM.coherence_umass(topics, toks)}
    cv = CM.coherence_cv(topics, toks)
    if cv is not None:
        out["coherence_cv"] = cv
    raw, kind = (cv, "cv") if cv is not None else (npmi, "npmi")
    out["coherence_pct"] = max(0.0, min(100.0, CM.to_percent_coherence(raw, kind) or 0.0))
    out["coherence_misura"] = kind
    return out


def tm_points(q: dict) -> float:
    return P.requirement_points(P.points_coherence(q.get("coherence_pct", 0.0)),
                                P.points_diversity(q.get("diversity_pct", 0.0)))


def _finalize(method, params, raw_assign: Sequence[int | None], raw_words: dict[int, list[str]], docs,
              rule: str) -> TopicModel:
    """Fonde i cluster con le stesse 3 parole, rinumera 0..k-1 per numerosità, pulisce le parole."""
    clean: dict[int, list[str]] = {}
    for t, ws in raw_words.items():
        seen: list[str] = []
        for w in ws:
            w = str(w).strip()
            if w and w not in seen:
                seen.append(w)
        if seen:
            clean[t] = seen[:N_WORDS]
    canon: dict[tuple, int] = {}
    remap: dict[int, int] = {}
    for t in sorted(clean):
        remap[t] = canon.setdefault(tuple(clean[t][:3]), t)
    assign = [(-1 if a is None or a == -1 or a not in remap else remap[a]) for a in raw_assign]
    sizes: dict[int, int] = {}
    for a in assign:
        if a != -1:
            sizes[a] = sizes.get(a, 0) + 1
    order = sorted(sizes, key=lambda t: (-sizes[t], t))
    new = {old: i for i, old in enumerate(order)}
    words = {new[t]: clean[t] for t in order}
    final = [new[a] if a != -1 else -1 for a in assign]
    q = quality(words, docs)
    return TopicModel(method, params, final, words, {t: default_name(w) for t, w in words.items()},
                      q, tm_points(q), rule)


REPRESENTATIONS = ("ctfidf", "keybert", "mmr")
REPRESENTATION_RULE = {
    "ctfidf": "prime 10 parole c-TF-IDF",
    "keybert": "prime 10 parole tra i 100 candidati c-TF-IDF, riordinate per somiglianza semantica al topic "
               "(KeyBERTInspired)",
    "mmr": "prime 10 parole c-TF-IDF riordinate con Maximal Marginal Relevance (meno parole quasi sinonime)",
}


def _representation(kind: str, seed: int):
    from bertopic.representation import KeyBERTInspired, MaximalMarginalRelevance
    if kind == "keybert":
        return KeyBERTInspired(top_n_words=N_WORDS, random_state=seed)
    if kind == "mmr":
        return MaximalMarginalRelevance(diversity=0.3, top_n_words=N_WORDS)
    return None


def fit_bertopic_variants(docs: Sequence[str], embeddings, *, min_topic_size: int = 10, seed: int = 42,
                          nr_topics="auto", word_model=None,
                          representations: Sequence[str] = ("ctfidf",)) -> list[TopicModel]:
    """Un solo clustering (UMAP+HDBSCAN, seed fisso) e più modi di scegliere le 10 parole chiave: le
    assegnazioni sono identiche tra le varianti, cambiano solo le parole (quindi coherence/diversity).
    Le varianti diverse da c-TF-IDF servono il modello di embedding per le parole (`word_model`)."""
    import numpy as np
    from bertopic import BERTopic
    from hdbscan import HDBSCAN
    from sklearn.feature_extraction.text import CountVectorizer
    from umap import UMAP

    docs = list(docs)
    n = len(docs)
    size = max(3, min(min_topic_size, n // 10))
    vec = CountVectorizer(stop_words=stopwords(), token_pattern=r"(?u)\b[^\W\d_]{3,}\b", lowercase=True)
    umap = UMAP(n_neighbors=max(2, min(15, n - 1)), n_components=5, min_dist=0.0, metric="cosine",
                random_state=seed)
    hdb = HDBSCAN(min_cluster_size=size, metric="euclidean", cluster_selection_method="eom",
                  prediction_data=True)
    model = BERTopic(embedding_model=word_model, vectorizer_model=vec, umap_model=umap, hdbscan_model=hdb,
                     language="multilingual", nr_topics=nr_topics, top_n_words=N_WORDS)
    topics, _ = model.fit_transform(docs, embeddings=np.asarray(embeddings))
    assign = [int(t) for t in topics]
    out = []
    for kind in representations:
        if kind != "ctfidf":
            if word_model is None:
                continue
            model.update_topics(docs, top_n_words=N_WORDS, vectorizer_model=vec,
                                representation_model=_representation(kind, seed))
        elif out:                                        # già calcolata al fit
            continue
        words = {int(t): [w for w, _ in (model.get_topic(t) or []) if w] for t in set(assign) if t != -1}
        out.append(_finalize("bertopic", {"min_topic_size": size, "nr_topics": nr_topics, "seed": seed,
                                          "parole": kind},
                             assign, words, docs,
                             "assegnazione HDBSCAN (un cluster per post); -1 = outlier di HDBSCAN; parole: "
                             + REPRESENTATION_RULE[kind]))
    return out


def fit_bertopic(docs: Sequence[str], embeddings, *, min_topic_size: int = 10, seed: int = 42,
                 nr_topics="auto") -> TopicModel:
    return fit_bertopic_variants(docs, embeddings, min_topic_size=min_topic_size, seed=seed,
                                 nr_topics=nr_topics)[0]


def fit_nmf(docs: Sequence[str], *, k: int = 10, seed: int = 42) -> TopicModel:
    import numpy as np
    from sklearn.decomposition import NMF
    from sklearn.feature_extraction.text import TfidfVectorizer

    docs = list(docs)
    vec = TfidfVectorizer(stop_words=stopwords(), token_pattern=r"(?u)\b[^\W\d_]{3,}\b", lowercase=True,
                          min_df=2, sublinear_tf=True)
    X = vec.fit_transform(docs)
    k = max(2, min(k, X.shape[1] - 1, X.shape[0] - 1))
    nmf = NMF(n_components=k, init="nndsvd", random_state=seed, max_iter=500)
    W = nmf.fit_transform(X)
    vocab = np.array(vec.get_feature_names_out())
    words = {t: list(vocab[np.argsort(-nmf.components_[t])[:N_WORDS]]) for t in range(k)}
    assign = [int(W[i].argmax()) if W[i].max() > 0 else -1 for i in range(len(docs))]
    return _finalize("nmf", {"k": k, "seed": seed}, assign, words, docs,
                     "topic dominante = argmax dei pesi NMF del documento; -1 = documento senza termini utili")


def run_topic_modeling(docs: Sequence[str], embeddings=None, *, seed: int = 42,
                       sizes: Sequence[int] = (5, 10, 15), nmf_ks: Sequence[int] = (8, 12, 16),
                       word_model=None, representations: Sequence[str] = REPRESENTATIONS,
                       log: Callable[[str], None] = lambda m: None) -> tuple[TopicModel, list[dict]]:
    """Prova BERTopic (se ci sono embedding) e NMF; tiene il modello con più punti."""
    tried: list[TopicModel] = []
    table: list[dict] = []
    if embeddings is not None:
        for s in sizes:
            try:
                tried.extend(fit_bertopic_variants(docs, embeddings, min_topic_size=s, seed=seed,
                                                   word_model=word_model, representations=representations))
            except Exception as exc:                      # noqa: BLE001 — si passa al ripiego
                log(f"BERTopic min_topic_size={s} fallito: {exc}")
    if not tried or all(m.n_topics < 2 for m in tried):
        for k in nmf_ks:
            try:
                tried.append(fit_nmf(docs, k=k, seed=seed))
            except Exception as exc:                      # noqa: BLE001
                log(f"NMF k={k} fallito: {exc}")
    if not tried:
        raise RuntimeError("topic modeling: nessun metodo è riuscito")
    for m in tried:
        table.append({"metodo": m.method, **m.params, "topic": m.n_topics, "punti": round(m.points, 2),
                      "outlier": sum(1 for a in m.assignments if a == -1),
                      **{k: round(v, 3) for k, v in m.quality.items() if isinstance(v, float)}})
    usable = [m for m in tried if m.n_topics >= 2] or tried
    best = max(usable, key=lambda m: (m.points, m.quality.get("coherence_pct", 0), -sum(a == -1 for a in m.assignments)))
    return best, table

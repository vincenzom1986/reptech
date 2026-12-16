"""Task 3 — Topic Modeling sul corpus del dataset di test (§5; consentito dal §2, senza etichette).

Due metodi in gara, stesso formato d'uscita, seed fisso: BERTopic (embedding di frase → UMAP → HDBSCAN →
c-TF-IDF) e NMF su TF-IDF (solo scikit-learn, quindi anche ripiego se mancano gli embedding).

Regole del §5 applicate qui:
- le parole chiave (fino a 10) vengono solo dai termini del topic (c-TF-IDF o pesi NMF), senza
  duplicati e senza aggiunte; il modo di sceglierle è una delle varianti di `REPRESENTATIONS`,
  dichiarata nella regola del modello;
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
N_CANDIDATES = 50          # termini del topic tra cui si scelgono le parole (varianti «bm25» e «cooc»)
MIN_WORD_DOCS = 3          # «cooc»: post in cui una parola deve comparire per essere scelta
EXTRA_STOPWORDS = frozenset("""
dall dell nell sull all coll quest quell dev nessun qualcun qualcuno
sto sta stai stiamo stanno faccio fare fatto posso puoi può possono devo deve abbia abbiamo
ieri oggi domani ancora sempre già tre due uno così anche però invece perché quindi
stesso stessa stessi stesse altro altra altri altre qualche alcuni alcune pure certo siano sarà saranno
veniva venivano quali volta volte tutta molta proprio mentre davvero purtroppo comunque infatti finalmente
nessuna nessuno nulla niente qualcosa ormai appena circa quasi troppo meno allora dunque oltre verso presso
tramite riesco riesce voglio vorrei vuole dovuto dovevo potuto avuto detto dice fanno fatta sembra pare credo penso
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
    choice: dict = field(default_factory=dict)     # perché è stato scelto rispetto all'altro metodo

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


def cooccurrence_words(candidates: dict[int, list[str]], docs: Sequence[str], *, k: int = N_WORDS,
                       rank_weight: float = 0.3, reuse_penalty: float = 0.3,
                       min_docs: int = MIN_WORD_DOCS) -> dict[int, list[str]]:
    """Sceglie fino a `k` parole tra i candidati di ogni topic (già in ordine di rilevanza), privilegiando
    quelle che compaiono negli stessi post: si parte dal primo candidato e si aggiunge ogni volta quello con
    NPMI medio più alto verso le parole già scelte. `rank_weight` dà un lieve vantaggio ai candidati più
    rilevanti, `reuse_penalty` sfavorisce le parole già prese da un topic precedente (diversità).
    I candidati presenti in meno di `min_docs` post entrano solo se gli altri non bastano: una parola vista
    in uno o due post (spesso un refuso) non descrive il topic, anche se «co-occorre» sempre.
    Non aggiunge parole e non dipende da modelli: è deterministica."""
    import math

    n = max(1, len(docs))
    where: dict[str, set[int]] = {}
    for i, d in enumerate(docs):
        for w in set(tokenize(d)):
            where.setdefault(w, set()).add(i)

    def npmi(a: str, b: str) -> float:
        A, B = where.get(a), where.get(b)
        both = len(A & B) if A and B else 0
        if not both:
            return -1.0
        if both == n:
            return 1.0
        p = both / n
        return math.log(p / (len(A) / n * len(B) / n)) / -math.log(p)

    out: dict[int, list[str]] = {}
    used: set[str] = set()
    for t in sorted(candidates):
        every = list(dict.fromkeys(w for w in candidates[t] if w))
        cands = [w for w in every if len(where.get(w, ())) >= min_docs]
        chosen = cands[:1]
        while len(chosen) < min(k, len(cands)):
            best, best_score = None, -math.inf
            for rank, w in enumerate(cands):
                if w in chosen:
                    continue
                score = (sum(npmi(w, c) for c in chosen) / len(chosen) - rank_weight * rank / len(cands)
                         - (reuse_penalty if w in used else 0.0))
                if score > best_score:                   # a parità resta il candidato più rilevante
                    best, best_score = w, score
            chosen.append(best)
        chosen += [w for w in every if w not in chosen][:max(0, k - len(chosen))]   # rari: solo per completare
        out[t] = chosen
        used.update(chosen)
    return out


REPRESENTATIONS = ("ctfidf", "bm25", "cooc", "keybert", "mmr")
REPRESENTATION_RULE = {
    "ctfidf": "prime 10 parole c-TF-IDF",
    "bm25": "prime 10 parole c-TF-IDF con pesatura BM25",
    "cooc": f"10 parole scelte tra i primi {N_CANDIDATES} termini c-TF-IDF (pesatura BM25) del topic: si parte dal "
            "termine più rilevante e si aggiunge ogni volta quello che compare più spesso negli stessi post delle "
            "parole già scelte (NPMI medio), con un lieve vantaggio ai termini più rilevanti e una penalità a "
            "quelli già usati da un altro topic",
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
    «keybert» e «mmr» servono il modello di embedding per le parole (`word_model`); «bm25» e «cooc» no."""
    import numpy as np
    from bertopic import BERTopic
    from bertopic.vectorizers import ClassTfidfTransformer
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
    ctfidf = {int(t): [w for w, _ in (model.get_topic(t) or []) if w] for t in set(topics) if t != -1}
    assign = [int(t) for t in topics]
    ids = [t for t in set(assign) if t != -1]

    def current() -> dict[int, list[str]]:
        return {int(t): [w for w, _ in (model.get_topic(t) or []) if w] for t in ids}

    out, done, bm25 = [], set(), None
    for kind in representations:
        if kind in done or kind not in REPRESENTATION_RULE:
            continue
        if kind in ("keybert", "mmr"):
            if word_model is None:
                continue
            model.update_topics(docs, top_n_words=N_WORDS, vectorizer_model=vec,
                                representation_model=_representation(kind, seed))
            words = current()
        elif kind == "ctfidf":
            words = ctfidf
        else:                                            # bm25, cooc: stessi candidati (BM25, primi 50)
            if bm25 is None:
                model.update_topics(docs, top_n_words=N_CANDIDATES, vectorizer_model=vec,
                                    ctfidf_model=ClassTfidfTransformer(bm25_weighting=True))
                bm25 = current()
            words = cooccurrence_words(bm25, docs) if kind == "cooc" else bm25
        done.add(kind)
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


def fit_nmf(docs: Sequence[str], *, k: int = 10, seed: int = 42, cooc: bool = False) -> TopicModel:
    """`cooc=True`: le 10 parole si scelgono per co-occorrenza tra i primi 50 termini di ogni componente."""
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
    top = N_CANDIDATES if cooc else N_WORDS
    words = {t: [str(w) for w in vocab[np.argsort(-nmf.components_[t])[:top]]] for t in range(k)}
    if cooc:
        words = cooccurrence_words(words, docs)
    assign = [int(W[i].argmax()) if W[i].max() > 0 else -1 for i in range(len(docs))]
    return _finalize("nmf", {"k": k, "seed": seed, "parole": "cooc" if cooc else "pesi"}, assign, words, docs,
                     "topic dominante = argmax dei pesi NMF del documento; -1 = documento senza termini utili; "
                     "parole: " + (f"10 scelte per co-occorrenza tra i primi {N_CANDIDATES} termini del componente "
                                   "(stessa regola di «cooc»)" if cooc else "prime 10 per peso NMF"))


NAMES = {"bertopic": "BERTopic", "nmf": "NMF"}


def _rank(m: TopicModel) -> tuple:
    return m.points, m.quality.get("coherence_pct", 0), -sum(a == -1 for a in m.assignments)


def explain_choice(best: TopicModel, tried: Sequence[TopicModel]) -> dict:
    """Quale criterio ha deciso fra il metodo scelto e il migliore dell'altro metodo, e di quanto."""
    it = lambda x: f"{x:.2f}".replace(".", ",")  # noqa: E731
    others = [m for m in tried if m.method != best.method]
    a = NAMES.get(best.method, best.method)
    if not others:
        return {"criterio": "unico metodo riuscito", "testo": f"{a} è l'unico metodo che ha dato un risultato."}
    rival = max(others, key=_rank)
    b = NAMES.get(rival.method, rival.method)
    (p1, c1, o1), (p2, c2, o2) = _rank(best), _rank(rival)
    out = {"scelto": best.method, "rivale": rival.method, "punti": [round(p1, 2), round(p2, 2)],
           "coerenza": [round(c1, 3), round(c2, 3)], "outlier": [-o1, -o2]}
    if p1 != p2:
        return {**out, "criterio": "punti", "divario": round(p1 - p2, 2),
                "testo": f"{a} ha più punti stimati di {b}: {it(p1)} contro {it(p2)}."}
    tie = f"{a} e {b} hanno gli stessi punti stimati ({it(p1)}). "
    if c1 != c2:
        gap = round(c1, 2) - round(c2, 2)               # coerente con i due valori scritti
        small = " Il divario è piccolo: se gli embedding variano anche di poco la scelta può cambiare." if gap < 2 else ""
        gap_text = it(gap) if gap >= 0.01 else "meno di 0,01"
        return {**out, "criterio": "coerenza", "divario": round(gap, 3),
                "testo": f"{tie}Ha deciso la coerenza delle parole chiave: {it(c1)} contro {it(c2)} su 100, cioè "
                         f"{gap_text} di differenza.{small}"}
    if o1 != o2:
        return {**out, "criterio": "outlier", "divario": o1 - o2,
                "testo": f"{tie}Anche la coerenza è uguale. Ha deciso il numero di post fuori dai gruppi: {-o1} contro {-o2}."}
    return {**out, "criterio": "ordine di prova", "divario": 0,
            "testo": f"{tie}Anche coerenza e post fuori dai gruppi sono uguali: resta il primo metodo provato."}


def run_topic_modeling(docs: Sequence[str], embeddings=None, *, seed: int = 42,
                       sizes: Sequence[int] = (5, 10, 15), nmf_ks: Sequence[int] = (8, 12, 16),
                       word_model=None, representations: Sequence[str] = REPRESENTATIONS,
                       log: Callable[[str], None] = lambda m: None) -> tuple[TopicModel, list[dict]]:
    """Mette in gara BERTopic (se ci sono embedding) e NMF, ciascuno con le sue varianti di parole chiave, e
    tiene il modello con più punti: nessuno dei due vince su tutti i corpus (NMF regge meglio i testi molto
    ripetitivi, BERTopic quelli vari), e NMF resta il ripiego se BERTopic non parte."""
    tried: list[TopicModel] = []
    table: list[dict] = []
    if embeddings is not None:
        for s in sizes:
            try:
                tried.extend(fit_bertopic_variants(docs, embeddings, min_topic_size=s, seed=seed,
                                                   word_model=word_model, representations=representations))
            except Exception as exc:                      # noqa: BLE001 — si passa al ripiego
                log(f"BERTopic min_topic_size={s} fallito: {exc}")
    for k in nmf_ks:
        for cooc in (False, True) if "cooc" in representations else (False,):
            try:
                tried.append(fit_nmf(docs, k=k, seed=seed, cooc=cooc))
            except Exception as exc:                      # noqa: BLE001
                log(f"NMF k={k} fallito: {exc}")
    if not tried:
        raise RuntimeError("topic modeling: nessun metodo è riuscito")
    for m in tried:
        table.append({"metodo": m.method, **m.params, "topic": m.n_topics, "punti": round(m.points, 2),
                      "outlier": sum(1 for a in m.assignments if a == -1),
                      **{k: round(v, 3) for k, v in m.quality.items() if isinstance(v, float)}})
    usable = [m for m in tried if m.n_topics >= 2] or tried
    best = max(usable, key=_rank)
    best.choice = explain_choice(best, usable)
    return best, table


def stability(docs: Sequence[str], embeddings, model: TopicModel, *, seeds: Sequence[int] | None = None,
              budget: float = 90.0, log: Callable[[str], None] = lambda m: None) -> dict:
    """Rifà i gruppi del modello scelto partendo da altri seed e misura quanto restano gli stessi (Adjusted Rand
    Index: 1 = identici, 0 = come a caso, sui post che stanno in un gruppo in entrambe le prove). È un controllo:
    la consegna non cambia. Si ferma da solo dopo `budget` secondi."""
    import time
    if model.method != "bertopic" or embeddings is None:
        return {"nota": "il metodo scelto non dipende dal seed"}
    from sklearn.metrics import adjusted_rand_score
    p, t0, runs = model.params, time.perf_counter(), []
    base = list(model.assignments)
    for s in seeds or (p["seed"] + 1, p["seed"] + 2):
        spent = time.perf_counter() - t0
        if runs and spent + spent / len(runs) > budget:
            log("stabilità: tempo esaurito, confronto con un seed in meno")
            break
        m = fit_bertopic_variants(docs, embeddings, min_topic_size=p["min_topic_size"], nr_topics=p["nr_topics"], seed=s,
                                  representations=("cooc",))[0]
        both = [(a, b) for a, b in zip(base, m.assignments) if a != -1 and b != -1]
        runs.append({"seed": s, "topic": m.n_topics, "outlier": sum(a == -1 for a in m.assignments),
                     "punti": round(m.points, 2),
                     "ari": round(float(adjusted_rand_score(*zip(*both))), 2) if len(both) > 1 else None})
    return {"prove": runs, "scelto": {"topic": model.n_topics, "outlier": sum(a == -1 for a in base),
                                      "punti": round(model.points, 2)}}

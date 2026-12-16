"""Motori LOCALI (nessun dato esce dall'ambiente) per i task 1 e 2, addestrati sul training set.

Per ogni task si provano poche configurazioni (feature × regolarizzazione) in validazione
incrociata a 5 fold sul SOLO training set (§2) e si tiene quella con più punti secondo le
tabelle della gara (`core.points`). Le predizioni fuori-fold restano disponibili per
combinare questi motori con l'LLM.

Feature: TF-IDF parole 1-2 + caratteri 3-5 (robusto su testi brevi e refusi), embedding di frase
multilingue (sentence-transformers, `embedder` iniettabile), o entrambi.

Dipendenze: numpy, scipy, scikit-learn (worker ML; import pigri, l'immagine web non le ha).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from app.reptech.core import points as P
from app.reptech.core.rdi.dataset import SENTIMENT_LABELS
from app.reptech.core.rdi.metrics import sentiment_metrics, topic_metrics
from app.reptech.core.rdi.taxonomy import Taxonomy

Embedder = Callable[[list[str]], "object"]          # testi → array (n, d) normalizzato
N_FOLDS = 5
MIN_LABEL_SUPPORT = 2
THRESHOLD_GRID = tuple(round(x * 0.05, 2) for x in range(1, 19))          # 0.05 … 0.90
FALLBACK_GRID = (None, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0)                    # None = mai forzare


# --- punteggi secondo le tabelle della gara ------------------------------------------------------

def sentiment_points(m: dict) -> float:
    return P.requirement_points(P.points_precision(m["neg_precision"]), P.points_recall(m["neg_recall"]),
                                P.points_f1(m["macro_f1"]))


def topic_points(m: dict, unclassified_mode: str = "gold_positive") -> float:
    """MR misurato con la Hamming Loss (§8.2); UR letterale o solo sui post con topic nel golden."""
    ur = m["unclassified_rate"] if unclassified_mode == "literal" else m["unclassified_rate_su_golden_con_topic"]
    return P.requirement_points(P.points_misclassification(m["hamming_loss"]), P.points_unclassified(ur))


# --- risultati -----------------------------------------------------------------------------------

@dataclass
class Candidate:
    name: str
    params: dict
    cv: dict                       # metriche fuori-fold sul training
    points: float                  # punti stimati (tabelle gara) sulla CV
    test_pred: list                # predizioni sul test (etichetta o lista di topic)
    oof_pred: list                 # predizioni fuori-fold sul training
    test_proba: object = None      # (n_test, k) per gli ensemble
    oof_proba: object = None
    extra: dict = field(default_factory=dict)


@dataclass
class TaskResult:
    best: Candidate
    candidates: list[Candidate]
    notes: list[str] = field(default_factory=list)

    def table(self) -> list[dict]:
        return [{"motore": c.name, "punti_cv": round(c.points, 2), **c.params,
                 **{k: round(v, 2) for k, v in c.cv.items() if isinstance(v, float)}}
                for c in sorted(self.candidates, key=lambda c: -c.points)]


def nested_estimate(candidates: Sequence[Candidate], gold: Sequence, metric: Callable, points: Callable,
                    tie: Callable, *, seed: int = 42, folds: int = N_FOLDS) -> dict | None:
    """Stima prudente: in ogni gruppo si usa il candidato scelto guardando SOLO gli altri gruppi. Il punteggio del
    vincitore è un po' ottimista, perché gli stessi post servono a sceglierlo e a dargli il voto; qui no.
    Non cambia la scelta: serve a dichiarare quanto ci si può fidare del numero."""
    import random
    n = len(gold)
    cands = [c for c in candidates if len(c.oof_pred) == n]
    if not cands or n < 2 * folds:
        return None
    order = list(range(n))
    random.Random(seed).shuffle(order)
    pred: list = [None] * n
    for f in range(folds):
        held = order[f::folds]
        rest = [i for i in range(n) if i not in set(held)]
        g = [gold[i] for i in rest]

        def rank(c):
            m = metric(g, [c.oof_pred[i] for i in rest])
            return points(m), tie(m)
        win = max(cands, key=rank)
        honest = win.extra.get("oof_nested") or win.oof_pred
        for i in held:
            pred[i] = honest[i]
    m = metric(list(gold), pred)
    return {"punti": round(points(m), 2), **{k: round(v, 2) for k, v in m.items() if isinstance(v, float)}}


# --- feature ---------------------------------------------------------------------------------------

def _tfidf():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion
    return FeatureUnion([
        ("w", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True, lowercase=True,
                              token_pattern=r"(?u)\b\w+\b")),
        ("c", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True,
                              lowercase=True)),
    ])


def _matrices(kind: str, train: list[str], test: list[str], emb_tr, emb_te):
    """(X_train, X_test) per il tipo di feature; TF-IDF stimato sul SOLO training."""
    import numpy as np
    from scipy import sparse
    if kind == "tfidf":
        v = _tfidf().fit(train)
        return v.transform(train), v.transform(test)
    if kind == "emb":
        return np.asarray(emb_tr), np.asarray(emb_te)
    v = _tfidf().fit(train)
    return (sparse.hstack([v.transform(train), sparse.csr_matrix(np.asarray(emb_tr) * 2.0)]).tocsr(),
            sparse.hstack([v.transform(test), sparse.csr_matrix(np.asarray(emb_te) * 2.0)]).tocsr())


def feature_kinds(has_embedder: bool) -> list[str]:
    return ["tfidf", "emb", "tfidf+emb"] if has_embedder else ["tfidf"]


EMBED_TASK = ("Classify an Italian social media post about banks and financial intermediaries by sentiment "
              "and topic")


def embedding_prefix(model_name: str) -> str:
    """Prefisso con cui il modello è stato addestrato: senza, la qualità degli embedding cala."""
    name = model_name.lower().split("/")[-1]
    if "instruct" in name or name.startswith("qwen3-embedding"):
        return f"Instruct: {EMBED_TASK}\nQuery: "
    if "e5" in name:
        return "query: "
    return ""


def sentence_embedder(model_name: str, *, batch_size: int = 64, device: str | None = None) -> Embedder:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name, device=device)
    prefix = embedding_prefix(model_name)

    def embed(texts: list[str]):
        import numpy as np
        # alcuni modelli (es. e5-large-instruct) escono in float16, che scipy.sparse rifiuta
        return np.asarray(model.encode([prefix + t for t in texts], batch_size=batch_size,
                                       normalize_embeddings=True, show_progress_bar=False), dtype="float32")
    embed.model_name = model_name  # type: ignore[attr-defined]
    embed.st_model = model         # type: ignore[attr-defined]  # per le parole chiave del topic modeling
    return embed


API_PROVIDERS = ("azure", "azure_ai", "openai", "cohere")


def is_api_embedding(model_name: str | None) -> bool:
    return bool(model_name) and model_name.split("/", 1)[0] in API_PROVIDERS


def api_embedder(model_name: str, *, api_key: str | None = None, api_base: str | None = None,
                 api_version: str | None = None, batch_size: int = 64, concurrency: int = 4,
                 timeout: float = 120.0) -> Embedder:
    """Embedding via API (es. Azure AI Foundry: azure/text-embedding-3-large, azure_ai/Cohere-…).
    Lotti in parallelo, vettori normalizzati come per i modelli locali; un lotto che fallisce si ritenta."""
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor

    import litellm
    kw = {k: v for k, v in {"api_key": api_key, "api_base": api_base, "api_version": api_version}.items() if v}
    if model_name.startswith("azure_ai/") and api_base and not api_base.rstrip("/").endswith("/models"):
        kw["api_base"] = api_base.rstrip("/") + "/models"     # endpoint Foundry per i modelli non OpenAI

    def one(batch: list[str]):
        last = None
        for _ in range(4):
            try:
                r = litellm.embedding(model=model_name, input=[t if t.strip() else "." for t in batch],
                                      timeout=timeout, **kw)
                return [d["embedding"] for d in sorted(r.data, key=lambda d: d["index"])]
            except Exception as exc:                          # noqa: BLE001 — ritenta, poi propaga
                last = exc
        raise last  # type: ignore[misc]

    def embed(texts: list[str]):
        texts = [(t or "")[:8000] for t in texts]
        batches = [texts[i:i + batch_size] for i in range(0, len(texts), batch_size)]
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            vecs = [v for part in pool.map(one, batches) for v in part]
        m = np.asarray(vecs, dtype="float32")
        return m / np.clip(np.linalg.norm(m, axis=1, keepdims=True), 1e-12, None)
    embed.model_name = model_name  # type: ignore[attr-defined]
    embed.st_model = _bertopic_backend(embed)  # type: ignore[attr-defined]
    return embed


def _bertopic_backend(embed):
    """Adattatore perché BERTopic usi lo stesso embedding (API) per scegliere le parole chiave."""
    try:
        from bertopic.backend import BaseEmbedder
    except Exception:                                         # noqa: BLE001 — BERTopic assente: niente varianti
        return None

    class _Api(BaseEmbedder):
        def embed(self, documents, verbose=False):
            return embed(list(documents))
    return _Api()


def make_embedder(model_name: str, **api) -> Embedder:
    return api_embedder(model_name, **api) if is_api_embedding(model_name) else sentence_embedder(model_name)


# --- Task 1: sentiment ---------------------------------------------------------------------------

def train_sentiment(train_texts: Sequence[str], labels: Sequence[str], test_texts: Sequence[str], *,
                    embedder: Embedder | None = None, emb_cache: dict | None = None, seed: int = 42,
                    c_grid: Sequence[float] = (1.0, 4.0)) -> TaskResult:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold

    tr, te, y = list(train_texts), list(test_texts), np.array(list(labels))
    notes: list[str] = []
    emb_tr, emb_te = _embeddings(embedder, tr, te, emb_cache)
    min_count = min((int((y == c).sum()) for c in set(y)), default=0)
    folds = max(2, min(N_FOLDS, min_count))
    if folds < N_FOLDS:
        notes.append(f"validazione a {folds} fold: una classe ha solo {min_count} esempi")
    classes = [c for c in SENTIMENT_LABELS if c in set(y)]
    cands: list[Candidate] = []
    for kind in feature_kinds(emb_tr is not None):
        Xtr, Xte = _matrices(kind, tr, te, emb_tr, emb_te)
        for C in c_grid:
            def make():
                return LogisticRegression(C=C, max_iter=3000, class_weight="balanced")
            oof_p = np.zeros((len(tr), len(classes)))
            skf = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
            for a, b in skf.split(Xtr, y):
                clf = make().fit(Xtr[a], y[a])
                oof_p[np.ix_(b, [classes.index(c) for c in clf.classes_])] = clf.predict_proba(Xtr[b])
            oof = [classes[i] for i in oof_p.argmax(1)]
            m = sentiment_metrics(list(y), oof)
            clf = make().fit(Xtr, y)
            te_p = np.zeros((len(te), len(classes)))
            te_p[:, [classes.index(c) for c in clf.classes_]] = clf.predict_proba(Xte)
            cands.append(Candidate(
                name=f"locale:{kind}+logreg", params={"feature": kind, "C": C},
                cv={k: v for k, v in m.items() if k in ("macro_f1", "neg_precision", "neg_recall", "accuracy")},
                points=sentiment_points(m), test_pred=[classes[i] for i in te_p.argmax(1)], oof_pred=oof,
                test_proba=te_p, oof_proba=oof_p, extra={"classes": classes}))
    best = max(cands, key=lambda c: (c.points, c.cv["macro_f1"]))
    return TaskResult(best, cands, notes)


# --- Task 2: topic analysis multi-label ----------------------------------------------------------

def decode_topics(proba_row, labels: Sequence[str], thresholds: Sequence[float], taxonomy: Taxonomy,
                  fallback: float | None) -> list[str]:
    cand = {lab: float(p) for lab, p, t in zip(labels, proba_row, thresholds) if p >= t}
    if not cand and fallback is not None and len(labels):
        i = int(max(range(len(labels)), key=lambda j: proba_row[j]))
        if proba_row[i] >= fallback:
            cand = {labels[i]: float(proba_row[i])}
    return taxonomy.finalize(cand)


def _tune_thresholds(Y, P_) -> list[float]:
    """Soglia per etichetta che minimizza gli errori (FP+FN) fuori-fold: è la Hamming Loss.

    A parità di errori si prende il CENTRO dell'intervallo ottimo (massimo margine): prendere un
    estremo è gratis in validazione ma fragile sul test, dove le probabilità si spostano.
    """
    out = []
    for j in range(Y.shape[1]):
        y, p = Y[:, j], P_[:, j]
        errs = [int(((p >= t) != (y == 1)).sum()) for t in THRESHOLD_GRID]
        best = min(errs)
        tied = [t for t, e in zip(THRESHOLD_GRID, errs) if e == best]
        out.append(tied[len(tied) // 2])
    return out


def train_topics(train_texts: Sequence[str], train_topics: Sequence[Sequence[str]], test_texts: Sequence[str],
                 taxonomy: Taxonomy, *, embedder: Embedder | None = None, emb_cache: dict | None = None,
                 seed: int = 42, c_grid: Sequence[float] = (1.0, 4.0),
                 unclassified_mode: str = "gold_positive") -> TaskResult:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import KFold

    tr, te = list(train_texts), list(test_texts)
    gold = [list(t) for t in train_topics]
    counts = {n: sum(1 for g in gold if n in g) for n in taxonomy.names}
    labels = [n for n in taxonomy.names if counts[n] >= MIN_LABEL_SUPPORT]
    unseen = [n for n in taxonomy.names if counts[n] < MIN_LABEL_SUPPORT]
    notes = []
    if unseen:
        notes.append(f"{len(unseen)} topic con meno di {MIN_LABEL_SUPPORT} esempi nel training: il motore "
                     f"locale non li predice ({', '.join(unseen[:8])}{'…' if len(unseen) > 8 else ''})")
    Y = np.array([[1 if lab in g else 0 for lab in labels] for g in gold]) if labels else np.zeros((len(tr), 0))
    emb_tr, emb_te = _embeddings(embedder, tr, te, emb_cache)
    cands: list[Candidate] = []
    for kind in feature_kinds(emb_tr is not None):
        Xtr, Xte = _matrices(kind, tr, te, emb_tr, emb_te)
        for C in c_grid:
            def fit_predict(Xa, Ya, Xb):
                Pb = np.zeros((Xb.shape[0], len(labels)))
                for j in range(len(labels)):
                    if Ya[:, j].min() == Ya[:, j].max():                  # fold senza positivi/negativi
                        Pb[:, j] = float(Ya[0, j])
                        continue
                    clf = LogisticRegression(C=C, max_iter=3000).fit(Xa, Ya[:, j])
                    Pb[:, j] = clf.predict_proba(Xb)[:, 1]
                return Pb
            oof_p = np.zeros((len(tr), len(labels)))
            splits = list(KFold(n_splits=min(N_FOLDS, len(tr)), shuffle=True, random_state=seed).split(Xtr))
            for a, b in splits:
                oof_p[b] = fit_predict(Xtr[a], Y[a], Xtr[b])
            thr = _tune_thresholds(Y, oof_p) if labels else []
            best_fb, best_pts, best_m, best_oof = None, -1.0, None, None
            for fb in FALLBACK_GRID:
                oof = [decode_topics(oof_p[i], labels, thr, taxonomy, fb) for i in range(len(tr))]
                m = topic_metrics(gold, oof, taxonomy.names)
                pts = topic_points(m, unclassified_mode)
                if pts > best_pts or (pts == best_pts and best_m and m["hamming_loss"] < best_m["hamming_loss"]):
                    best_fb, best_pts, best_m, best_oof = fb, pts, m, oof
            nested: list = [[] for _ in tr]            # soglie scelte senza il gruppo su cui si misura
            for a, b in splits:
                t_a = _tune_thresholds(Y[a], oof_p[a]) if labels else []
                for i in b:
                    nested[i] = decode_topics(oof_p[i], labels, t_a, taxonomy, best_fb)
            te_p = fit_predict(Xtr, Y, Xte)
            cands.append(Candidate(
                name=f"locale:{kind}+logreg-ovr", params={"feature": kind, "C": C, "fallback_top1": best_fb},
                cv={k: v for k, v in best_m.items() if isinstance(v, float)}, points=best_pts,
                test_pred=[decode_topics(te_p[i], labels, thr, taxonomy, best_fb) for i in range(len(te))],
                oof_pred=best_oof, test_proba=te_p, oof_proba=oof_p,
                extra={"labels": labels, "thresholds": thr, "oof_nested": nested}))
    best = max(cands, key=lambda c: (c.points, -c.cv["hamming_loss"]))
    return TaskResult(best, cands, notes)


def _embeddings(embedder, tr, te, cache):
    if embedder is None:
        return None, None
    if cache is not None and "train" in cache and "test" in cache:
        return cache["train"], cache["test"]
    e_tr, e_te = embedder(tr), embedder(te)
    if cache is not None:
        cache.update(train=e_tr, test=e_te)
    return e_tr, e_te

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


def sentence_embedder(model_name: str, *, batch_size: int = 64, device: str | None = None) -> Embedder:
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_name, device=device)

    def embed(texts: list[str]):
        return model.encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
    embed.model_name = model_name  # type: ignore[attr-defined]
    return embed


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
            for a, b in KFold(n_splits=min(N_FOLDS, len(tr)), shuffle=True, random_state=seed).split(Xtr):
                oof_p[b] = fit_predict(Xtr[a], Y[a], Xtr[b])
            thr = _tune_thresholds(Y, oof_p) if labels else []
            best_fb, best_pts, best_m, best_oof = None, -1.0, None, None
            for fb in FALLBACK_GRID:
                oof = [decode_topics(oof_p[i], labels, thr, taxonomy, fb) for i in range(len(tr))]
                m = topic_metrics(gold, oof, taxonomy.names)
                pts = topic_points(m, unclassified_mode)
                if pts > best_pts or (pts == best_pts and best_m and m["hamming_loss"] < best_m["hamming_loss"]):
                    best_fb, best_pts, best_m, best_oof = fb, pts, m, oof
            te_p = fit_predict(Xtr, Y, Xte)
            cands.append(Candidate(
                name=f"locale:{kind}+logreg-ovr", params={"feature": kind, "C": C, "fallback_top1": best_fb},
                cv={k: v for k, v in best_m.items() if isinstance(v, float)}, points=best_pts,
                test_pred=[decode_topics(te_p[i], labels, thr, taxonomy, best_fb) for i in range(len(te))],
                oof_pred=best_oof, test_proba=te_p, oof_proba=oof_p,
                extra={"labels": labels, "thresholds": thr}))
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

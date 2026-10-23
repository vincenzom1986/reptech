"""Metriche della RDI (RF-IA-MON-OBB-002/004), puro Python.

Tutte le metriche "da tabella" sono restituite in percentuale (0–100), la scala delle
tabelle punti di `points.py`. Le coherence restano grezze: la formula usata dalla Banca
non è ancora nota (spec §5.1), `to_percent_coherence` fa una mappatura PROVVISORIA.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from itertools import combinations
from typing import Callable, Iterable, Sequence

from app.reptech.core.labels import NEGATIVE_CLASSES, SENTIMENT_CLASSES, normalize_label

NONE_TOPIC = "__none__"


def _check_len(a: Sequence, b: Sequence) -> None:
    if len(a) != len(b):
        raise ValueError(f"lunghezze diverse: {len(a)} vs {len(b)}")


def _pct(num: float, den: float) -> float:
    return 100.0 * num / den if den else 0.0


# --- sentiment (QUAN-001) ------------------------------------------------------------------

def negative_precision_recall(y_true: Sequence[str], y_pred: Sequence[str]) -> tuple[float, float]:
    """Precision e recall sulle classi "fortemente negativo" ∪ "negativo" aggregate (MISURA-1/2)."""
    _check_len(y_true, y_pred)
    t = [normalize_label(x) in NEGATIVE_CLASSES for x in y_true]
    p = [normalize_label(x) in NEGATIVE_CLASSES for x in y_pred]
    tp = sum(1 for a, b in zip(t, p) if a and b)
    return _pct(tp, sum(p)), _pct(tp, sum(t))


def macro_f1(y_true: Sequence[str], y_pred: Sequence[str], *, weighted: bool = False) -> float:
    """Macro-F1 (MISURA-3) sulle classi presenti in gold ∪ predizioni.

    `weighted=True` pesa per il supporto nel gold: il bando dice "eventualmente pesati per la
    numerosità della classe" (spec §5.5), quindi l'harness riporta entrambe.
    """
    _check_len(y_true, y_pred)
    t = [normalize_label(x) for x in y_true]
    p = [normalize_label(x) for x in y_pred]
    labels = [c for c in SENTIMENT_CLASSES if c in set(t) | set(p)]
    support = Counter(t)
    f1s: dict[str, float] = {}
    for c in labels:
        tp = sum(1 for a, b in zip(t, p) if a == c and b == c)
        fp = sum(1 for a, b in zip(t, p) if a != c and b == c)
        fn = sum(1 for a, b in zip(t, p) if a == c and b != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1s[c] = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    if not labels:
        return 0.0
    if weighted:
        total = sum(support.values())
        return 100.0 * sum(f1s[c] * support[c] for c in labels) / total if total else 0.0
    return 100.0 * sum(f1s.values()) / len(labels)


# --- topic rule-based / semi-supervisionato (QUAN-003) --------------------------------------

def _topic(x) -> str:
    if x is None:
        return NONE_TOPIC
    s = str(x).strip()
    return NONE_TOPIC if s in ("", NONE_TOPIC) else s


def topic_rates(gold: Sequence, pred: Sequence, *,
                exclude_true_none_from_unclassified: bool = False) -> dict:
    """Misclassification e Unclassified rate, in %, sul totale dei testi.

    - unclassified: predizione "nessun topic";
    - misclassified: topic predetto diverso dal gold (incluso gold "nessuno" con topic predetto).

    La variante `exclude_true_none_from_unclassified` non conta come non classificati i testi
    che anche nel gold non hanno topic: serve se il golden della Banca ha una classe "altro"
    (spec §5.2).
    """
    _check_len(gold, pred)
    g = [_topic(x) for x in gold]
    p = [_topic(x) for x in pred]
    n = len(g)
    unclassified = sum(
        1 for a, b in zip(g, p)
        if b == NONE_TOPIC and not (exclude_true_none_from_unclassified and a == NONE_TOPIC))
    misclassified = sum(1 for a, b in zip(g, p) if b != NONE_TOPIC and b != a)
    correct = sum(1 for a, b in zip(g, p) if a == b)
    return {"misclassification": _pct(misclassified, n), "unclassified": _pct(unclassified, n),
            "accuracy": _pct(correct, n), "n": n}


# --- topic modelling non supervisionato (QUAN-002) -----------------------------------------

def topic_diversity(topics_words: Sequence[Sequence[str]], top_k: int = 25) -> float:
    """Quota di parole uniche nelle top-k di tutti i topic (Dieng et al.), in %."""
    words = [w for t in topics_words for w in list(t)[:top_k]]
    return _pct(len(set(words)), len(words))


def _doc_sets(docs_tokens: Iterable[Iterable[str]]) -> list[set[str]]:
    return [set(d) for d in docs_tokens]


def _top_words(topics_words, top_n: int) -> list[list[str]]:
    out = [list(t)[:top_n] for t in topics_words]
    if any(len(t) < 2 for t in out):
        raise ValueError("ogni topic deve avere almeno 2 parole")
    return out


def coherence_npmi(topics_words, docs_tokens, top_n: int = 10) -> float:
    """NPMI medio sulle coppie di parole di ogni topic (co-occorrenza per documento), in [-1, 1].

    Coppie mai co-occorrenti (o con una parola assente dal corpus) valgono -1.
    """
    docs = _doc_sets(docs_tokens)
    d = len(docs)
    if not d:
        raise ValueError("corpus di riferimento vuoto")
    topics = _top_words(topics_words, top_n)
    scores = []
    for words in topics:
        vals = []
        for a, b in combinations(words, 2):
            pa = sum(1 for s in docs if a in s) / d
            pb = sum(1 for s in docs if b in s) / d
            pab = sum(1 for s in docs if a in s and b in s) / d
            if pab == 0:
                vals.append(-1.0)
            elif pab == 1.0:
                vals.append(1.0)
            else:
                vals.append(math.log(pab / (pa * pb)) / -math.log(pab))
        scores.append(sum(vals) / len(vals))
    return sum(scores) / len(scores)


def coherence_umass(topics_words, docs_tokens, top_n: int = 10) -> float:
    """UMass (Mimno et al.): media di log((D(wi,wj)+1)/D(wj)) con wj di rango più alto."""
    docs = _doc_sets(docs_tokens)
    topics = _top_words(topics_words, top_n)
    scores = []
    for words in topics:
        vals = []
        for j, i in combinations(range(len(words)), 2):
            dj = sum(1 for s in docs if words[j] in s)
            if not dj:
                continue
            dij = sum(1 for s in docs if words[i] in s and words[j] in s)
            vals.append(math.log((dij + 1) / dj))
        if vals:
            scores.append(sum(vals) / len(vals))
    return sum(scores) / len(scores) if scores else float("nan")


def coherence_cv(topics_words, docs_tokens, top_n: int = 10) -> float | None:
    """C_v via gensim (dipendenza opzionale, requirements-train.txt). None se non installato."""
    try:
        from gensim.corpora import Dictionary
        from gensim.models.coherencemodel import CoherenceModel
    except ImportError:
        return None
    texts = [list(d) for d in docs_tokens]
    dictionary = Dictionary(texts)
    topics = [w for w in _top_words(topics_words, top_n)]
    cm = CoherenceModel(topics=topics, texts=texts, dictionary=dictionary,
                        coherence="c_v", topn=top_n)
    return float(cm.get_coherence())


def to_percent_coherence(raw: float, kind: str) -> float | None:
    """Mappatura PROVVISORIA sulla scala % delle tabelle (finché la Banca non chiarisce)."""
    if kind == "npmi":
        return (raw + 1.0) / 2.0 * 100.0
    if kind == "cv":
        return raw * 100.0
    if kind == "umass":
        return None  # non limitata: nessuna mappatura sensata
    raise ValueError(f"tipo di coherence sconosciuto: {kind!r}")


# --- incertezza ----------------------------------------------------------------------------

def bootstrap_ci(fn: Callable[..., float], *arrays: Sequence, n: int = 1000, seed: int = 0,
                 alpha: float = 0.05) -> tuple[float, float]:
    """Intervallo bootstrap percentile di `fn(*arrays)` ricampionando le righe con reimmissione."""
    if not arrays:
        raise ValueError("serve almeno un array")
    size = len(arrays[0])
    for a in arrays[1:]:
        _check_len(arrays[0], a)
    rng = random.Random(seed)
    stats = []
    for _ in range(n):
        idx = [rng.randrange(size) for _ in range(size)]
        stats.append(fn(*[[a[i] for i in idx] for a in arrays]))
    stats.sort()
    lo = stats[int(math.floor(alpha / 2 * (n - 1)))]
    hi = stats[int(math.ceil((1 - alpha / 2) * (n - 1)))]
    return lo, hi

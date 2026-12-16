"""Misure del §8 per la prova RDI (sentiment a 3 classi, topic multi-label).

Le definizioni esatte usate dalla Banca non sono pubblicate: si riportano la forma standard e,
dove ambigua, le varianti (dichiarate nella documentazione).

- Sentiment (RF-IA-MON-QUAN-001): F1 macro sulle 3 classi, Precision e Recall della classe
  "negativo".
- Topic analysis (RF-IA-MON-QUAN-003):
  * Hamming Loss = errori etichetta-per-etichetta / (post × etichette della tassonomia);
  * Misclassification Rate = quota di post il cui insieme predetto ≠ insieme golden;
  * Unclassified Rate = quota di post senza alcun topic predetto (variante: solo tra quelli che
    nel golden hanno almeno un topic).
- Topic modeling (RF-IA-MON-QUAN-002): coherence e diversity da `app.reptech.core.metrics`.
"""
from __future__ import annotations

from collections import Counter
from typing import Sequence

from app.reptech.core.rdi.dataset import SENTIMENT_LABELS


def _pct(a: float, b: float) -> float:
    return 100.0 * a / b if b else 0.0


def sentiment_metrics(gold: Sequence[str], pred: Sequence[str]) -> dict:
    if len(gold) != len(pred):
        raise ValueError("lunghezze diverse")
    per_class = {}
    for c in SENTIMENT_LABELS:
        tp = sum(1 for g, p in zip(gold, pred) if g == c and p == c)
        fp = sum(1 for g, p in zip(gold, pred) if g != c and p == c)
        fn = sum(1 for g, p in zip(gold, pred) if g == c and p != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per_class[c] = {"precision": 100 * prec, "recall": 100 * rec, "f1": 100 * f1,
                        "supporto": sum(1 for g in gold if g == c)}
    present = [c for c in SENTIMENT_LABELS if per_class[c]["supporto"] or c in set(pred)]
    macro = sum(per_class[c]["f1"] for c in present) / len(present) if present else 0.0
    confusion = {g: {p: sum(1 for a, b in zip(gold, pred) if a == g and b == p) for p in SENTIMENT_LABELS}
                 for g in SENTIMENT_LABELS}
    return {
        "macro_f1": macro,
        "neg_precision": per_class["negativo"]["precision"],
        "neg_recall": per_class["negativo"]["recall"],
        "accuracy": _pct(sum(1 for g, p in zip(gold, pred) if g == p), len(gold)),
        "per_classe": per_class,
        "confusione": confusion,
        "n": len(gold),
    }


def topic_metrics(gold: Sequence[Sequence[str]], pred: Sequence[Sequence[str]],
                  labels: Sequence[str]) -> dict:
    if len(gold) != len(pred):
        raise ValueError("lunghezze diverse")
    n, L = len(gold), max(1, len(labels))
    errors = exact = unclassified = unclassified_pos = gold_pos = 0
    tp = fp = fn = 0
    for g, p in zip(gold, pred):
        gs, ps = set(g), set(p)
        errors += len(gs ^ ps)
        exact += gs == ps
        tp += len(gs & ps)
        fp += len(ps - gs)
        fn += len(gs - ps)
        if not ps:
            unclassified += 1
        if gs:
            gold_pos += 1
            unclassified_pos += not ps
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {
        "hamming_loss": _pct(errors, n * L),
        "misclassification_rate": _pct(n - exact, n),
        "unclassified_rate": _pct(unclassified, n),
        "unclassified_rate_su_golden_con_topic": _pct(unclassified_pos, gold_pos),
        "subset_accuracy": _pct(exact, n),
        "micro_precision": 100 * prec,
        "micro_recall": 100 * rec,
        "micro_f1": 100 * (2 * prec * rec / (prec + rec)) if prec + rec else 0.0,
        "golden_senza_topic": _pct(n - gold_pos, n),
        "n": n,
    }


def per_topic_metrics(gold: Sequence[Sequence[str]], pred: Sequence[Sequence[str]], labels: Sequence[str]) -> list[dict]:
    """Una riga per topic, dai più sbagliati: la media sui post nasconde un topic che va male da solo."""
    rows = []
    for lab in labels:
        tp = sum(lab in g and lab in p for g, p in zip(gold, pred))
        n, k = sum(lab in g for g in gold), sum(lab in p for p in pred)
        if not n and not k:
            continue
        rows.append({"topic": lab, "supporto": n, "trovati": tp, "mancati": n - tp, "in_piu": k - tp,
                     "precision": _pct(tp, k), "recall": _pct(tp, n), "f1": 100.0 * 2 * tp / (n + k)})
    return sorted(rows, key=lambda r: (-(r["mancati"] + r["in_piu"]), r["topic"]))


def label_frequencies(sets: Sequence[Sequence[str]]) -> Counter:
    return Counter(x for s in sets for x in s)

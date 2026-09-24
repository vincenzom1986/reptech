"""Tabelle di conversione metrica → punti della RDI.

Fonte: All. B.2 V2 §4, nella versione rettificata da Chiarimenti e rettifiche n.1.
Input sempre in percentuale (0–100). Ogni misura vale 0–10 punti; il punteggio di un
requisito è la media aritmetica delle sue misure (B.2, Tab. 2).

Ambiguità del bando: nelle Tab. 8 e 9 i valori esatti 2% (misclassification) e 3%
(unclassified) non rientrano in nessuna riga ("> 2% e <= 4%" → 9, "< 2%" → 10).
Scelta conservativa: 9 punti.
"""
from __future__ import annotations

import math

RDI_THRESHOLD = 6          # RF-IA-MON-OBB-005: somma QUAN-001+002+003 minima, pena esclusione
RDI_MARGIN_TARGET = 9      # target interno: soglia + 3 (golden interno ≠ golden della Banca)

_NDIGITS = 6               # assorbe il rumore float sui bordi (es. 55.000000000000004)


def _pct(value: float) -> float:
    v = round(float(value), _NDIGITS)
    if not 0.0 <= v <= 100.0:
        raise ValueError(f"percentuale fuori da [0, 100]: {value}")
    return v


def _ascending(value: float, base: float, step: float) -> int:
    """Tabelle "più alto è meglio": < base → 0, poi +1 punto ogni `step`, tetto 10."""
    v = _pct(value)
    if v < base:
        return 0
    return min(10, int(round((v - base) / step, _NDIGITS) // 1) + 1)


def _descending(value: float, best: float, step: float) -> int:
    """Tabelle "più basso è meglio": < best → 10, (best+k·step, best+(k+1)·step] → 9-k, oltre → 0."""
    v = _pct(value)
    if v < best:
        return 10
    if v == best:
        return 9  # bordo non coperto dal bando: scelta conservativa
    return max(0, 10 - math.ceil(round((v - best) / step, _NDIGITS)))


def points_precision(pct: float) -> int:
    """Tab. 4; stessa scala per macro-F1 (Tab. 6) e topic coherence/diversity (Tab. 7)."""
    return _ascending(pct, 50.0, 5.0)


points_f1 = points_precision
points_coherence = points_precision
points_diversity = points_precision


def points_recall(pct: float) -> int:
    """Tab. 5."""
    return _ascending(pct, 60.0, 4.0)


def points_misclassification(pct: float) -> int:
    """Tab. 8."""
    return _descending(pct, 2.0, 2.0)


def points_unclassified(pct: float) -> int:
    """Tab. 9."""
    return _descending(pct, 3.0, 3.0)


def requirement_points(*measure_points: float) -> float:
    if not measure_points:
        raise ValueError("serve almeno una misura")
    return sum(measure_points) / len(measure_points)


def rdi_total(sentiment: float, topic_unsup: float, topic_rules: float) -> float:
    """Somma dei punteggi di QUAN-001, QUAN-002, QUAN-003 (0–30)."""
    return sentiment + topic_unsup + topic_rules

"""Scala di sentiment a 5 livelli della gara (RF-SOCIAL-OBB-010, RF-NEWS-OBB-004).

Giudizio discreto + score numerico in [-1, 1]. Lo score è sempre coerente col giudizio
(criterio "coerenza" di RF-IA-MOD-OBB-004): cade nell'intervallo della classe assegnata.
Decimali: 2 per i post, 1 per le news.
"""
from __future__ import annotations

import math
import re
from typing import Sequence

SENTIMENT_CLASSES = ("fortemente negativo", "negativo", "neutro", "positivo", "fortemente positivo")
NEGATIVE_CLASSES = frozenset({"fortemente negativo", "negativo"})
CLASS_VALUES = (-1.0, -0.5, 0.0, 0.5, 1.0)

# Intervalli di score per classe: (min, max, min_incluso, max_incluso).
CLASS_BOUNDS: dict[str, tuple[float, float, bool, bool]] = {
    "fortemente negativo": (-1.0, -0.6, True, True),
    "negativo": (-0.6, -0.2, False, True),
    "neutro": (-0.2, 0.2, False, False),
    "positivo": (0.2, 0.6, True, False),
    "fortemente positivo": (0.6, 1.0, True, True),
}

DECIMALS = {"post": 2, "news": 1}

_SYNONYMS = {
    "molto negativo": "fortemente negativo",
    "fortemente negativo": "fortemente negativo",
    "negativo": "negativo",
    "neutro": "neutro",
    "neutrale": "neutro",
    "positivo": "positivo",
    "molto positivo": "fortemente positivo",
    "fortemente positivo": "fortemente positivo",
}


def normalize_label(s: str) -> str:
    key = re.sub(r"[\s_\-]+", " ", (s or "").strip().lower())
    if key not in _SYNONYMS:
        raise ValueError(f"classe di sentiment sconosciuta: {s!r}")
    return _SYNONYMS[key]


def score_to_class(score: float) -> str:
    if not -1.0 <= score <= 1.0:
        raise ValueError(f"score fuori da [-1, 1]: {score}")
    for label, (lo, hi, lo_inc, hi_inc) in CLASS_BOUNDS.items():
        if (score > lo or (lo_inc and score == lo)) and (score < hi or (hi_inc and score == hi)):
            return label
    raise AssertionError("intervalli non esaustivi")  # pragma: no cover


def expected_score(probs: Sequence[float]) -> float:
    """Valore atteso Σ pₖ·vₖ sulle 5 classi (probabilità nell'ordine di SENTIMENT_CLASSES)."""
    if len(probs) != len(CLASS_VALUES):
        raise ValueError(f"servono {len(CLASS_VALUES)} probabilità, ricevute {len(probs)}")
    return float(sum(p * v for p, v in zip(probs, CLASS_VALUES)))


def coherent_score(label: str, score: float, source: str) -> float:
    """Arrotonda lo score ai decimali della fonte e lo vincola all'intervallo della classe.

    I bordi aperti si spostano di un passo di arrotondamento verso l'interno, così lo score
    arrotondato non scivola mai nella classe adiacente.
    """
    if source not in DECIMALS:
        raise ValueError(f"fonte sconosciuta: {source!r} (attese: {sorted(DECIMALS)})")
    label = normalize_label(label)
    d = DECIMALS[source]
    step = 10 ** -d
    lo, hi, lo_inc, hi_inc = CLASS_BOUNDS[label]
    lo_ok = lo if lo_inc else lo + step
    hi_ok = hi if hi_inc else hi - step
    value = round(max(-1.0, min(1.0, float(score))), d)
    value = min(max(value, lo_ok), hi_ok)
    value = round(value, d)
    return 0.0 if math.copysign(1.0, value) < 0 and value == 0 else value

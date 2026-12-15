"""Scala di sentiment a 5 livelli della gara (RF-SOCIAL-OBB-010, RF-NEWS-OBB-004).

Giudizio discreto + score numerico in [-1, 1]. Lo score è sempre coerente col giudizio
(criterio "coerenza" di RF-IA-MOD-OBB-004): cade nell'intervallo della classe assegnata.
Decimali: 2 per i post, 1 per le news.

Lo score è continuo (`resolve_score`): quello proposto dal modello linguistico insieme alla classe,
oppure il valore atteso sulle probabilità delle cinque classi quando il classificatore le fornisce;
in entrambi i casi comanda la classe (`coherent_score`). Se manca o non è valido vale il valore
fisso della classe. Il metodo usato accompagna lo score (`SCORE_METHODS`).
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

# Come è stato ottenuto lo score: proposto dal modello, valore atteso sulle probabilità, valore fisso della classe
SCORE_MODEL, SCORE_EXPECTED, SCORE_CLASS = "modello", "valore_atteso", "classe"
SCORE_METHODS = (SCORE_MODEL, SCORE_EXPECTED, SCORE_CLASS)
PROBS_SUM_TOLERANCE = 0.01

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


def class_value(label: str) -> float:
    """Valore fisso della classe (-1, -0,5, 0, 0,5, 1)."""
    return CLASS_VALUES[SENTIMENT_CLASSES.index(normalize_label(label))]


def _number(x) -> float | None:
    """Numero finito (anche scritto come testo), altrimenti None. I booleani non sono numeri."""
    if isinstance(x, bool) or not isinstance(x, (int, float, str)):
        return None
    try:
        v = float(x)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def valid_score(x) -> float | None:
    """Lo score proposto se è un numero tra -1 e 1, altrimenti None."""
    v = _number(x)
    return v if v is not None and -1.0 <= v <= 1.0 else None


def valid_probs(probs) -> tuple[float, ...] | None:
    """Le probabilità delle cinque classi se sono cinque numeri tra 0 e 1 che sommano a 1 (entro
    `PROBS_SUM_TOLERANCE`), altrimenti None."""
    if not isinstance(probs, (list, tuple)) or len(probs) != len(CLASS_VALUES):
        return None
    values = [_number(p) for p in probs]
    if any(v is None or not 0.0 <= v <= 1.0 for v in values):
        return None
    return tuple(values) if abs(sum(values) - 1.0) <= PROBS_SUM_TOLERANCE else None


def resolve_score(label: str, source: str, proposed=None, probs=None) -> tuple[float, str]:
    """(score, metodo) di un contenuto classificato `label` (RF-SOCIAL-OBB-010).

    Con le probabilità delle cinque classi lo score è il loro valore atteso («valore_atteso»);
    altrimenti è quello proposto dal modello, se è un numero tra -1 e 1 («modello»); altrimenti il
    valore fisso della classe («classe»). Comanda sempre la classe: lo score è vincolato al suo
    intervallo e arrotondato ai decimali della fonte."""
    p = valid_probs(probs)
    if p is not None:
        return coherent_score(label, expected_score(p), source), SCORE_EXPECTED
    v = valid_score(proposed)
    if v is not None:
        return coherent_score(label, v, source), SCORE_MODEL
    return coherent_score(label, class_value(label), source), SCORE_CLASS


def keep_score(label: str, source: str, saved, method: str | None) -> tuple[float, str]:
    """(score, metodo) quando la classe di un contenuto già salvato viene corretta: uno score proposto
    dal modello o ricavato dalle probabilità si mantiene, riportato nell'intervallo della nuova
    classe, e il metodo resta quello d'origine; se lo score era il valore fisso della classe, vale
    il valore fisso della nuova."""
    v = valid_score(saved)
    if method in (SCORE_MODEL, SCORE_EXPECTED) and v is not None:
        return coherent_score(label, v, source), method
    return coherent_score(label, class_value(label), source), SCORE_CLASS

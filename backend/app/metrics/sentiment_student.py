"""«Allievo» del sentiment: un modello piccolo che impara dai voti dati dall'AI («maestro»).

Naive Bayes multinomiale su parole e coppie di parole, scritto a mano (nessuna libreria in più,
pochi MB, secondi su decine di migliaia di righe). Impara a dire negativo / neutro / positivo e
restituisce un punteggio in [-1, 1] = P(positivo) - P(negativo).

Prima di essere usato si misura su esempi che non ha visto (`train_and_validate`): se non batte
di almeno `MIN_GAIN` la risposta «tutti della classe più frequente», NON si applica.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

VERSION = "student@v1"
CLASSES = ("neg", "neu", "pos")
POS_T, NEG_T = 0.33, -0.33          # stesse soglie del resto del tool
MIN_EXAMPLES = 50                    # sotto questa soglia non si addestra
MIN_HOLDOUT = 10
MIN_GAIN = 0.05                      # accuratezza minima sopra la classe più frequente
_HOLDOUT_EVERY = 5                   # 1 esempio su 5 resta fuori dall'addestramento
_MIN_DF = 2                          # una parola vale solo se compare in ≥2 testi
_TOKEN = re.compile(r"\w+", re.UNICODE)


def to_class(score: float) -> str:
    return "pos" if score > POS_T else "neg" if score < NEG_T else "neu"


def _features(text: str) -> list[str]:
    toks = _TOKEN.findall((text or "").lower())
    return toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]


@dataclass
class StudentModel:
    vocab_logp: dict[str, dict[str, float]]    # classe -> {feature: log P(feature|classe)}
    prior_logp: dict[str, float]

    def probs(self, text: str) -> dict[str, float]:
        known = self.vocab_logp[CLASSES[0]]          # stesso vocabolario per le tre classi
        feats = [f for f in _features(text) if f in known]
        logs = {c: self.prior_logp[c] + sum(self.vocab_logp[c][f] for f in feats) for c in CLASSES}
        m = max(logs.values())
        exps = {c: math.exp(v - m) for c, v in logs.items()}
        z = sum(exps.values())
        return {c: v / z for c, v in exps.items()}

    def score(self, text: str) -> float:
        known = self.vocab_logp[CLASSES[0]]
        if not any(f in known for f in _features(text)):
            return 0.0                       # nessuna parola nota: non si inventa un voto
        p = self.probs(text)
        return round(p["pos"] - p["neg"], 3)


def fit(examples: list[tuple[str, str]], alpha: float = 1.0) -> StudentModel:
    """`examples` = [(testo, classe)]. Vocabolario: parole/coppie in ≥ _MIN_DF testi."""
    df: Counter = Counter()
    per_class: dict[str, Counter] = {c: Counter() for c in CLASSES}
    n_class: Counter = Counter()
    for text, cls in examples:
        feats = _features(text)
        df.update(set(feats))
        per_class[cls].update(feats)
        n_class[cls] += 1
    vocab = {f for f, n in df.items() if n >= _MIN_DF}
    v = max(len(vocab), 1)
    n = sum(n_class.values())
    vocab_logp, prior = {}, {}
    for c in CLASSES:
        tot = sum(cnt for f, cnt in per_class[c].items() if f in vocab)
        denom = tot + alpha * v
        vocab_logp[c] = {f: math.log((per_class[c][f] + alpha) / denom) for f in vocab}
        prior[c] = math.log(1 / len(CLASSES))   # priori uguali: senza parole utili si resta sul neutro
    return StudentModel(vocab_logp, prior)


@dataclass
class Validation:
    ok: bool
    reason: str | None
    accuracy: float | None
    baseline: float | None
    n_train: int
    n_holdout: int
    per_class: dict[str, int]


def train_and_validate(examples: list[tuple[str, float]]) -> tuple[StudentModel | None, Validation]:
    """`examples` = [(testo, punteggio dato dal maestro)]. Ogni 5° esempio resta fuori per la prova."""
    labeled = [(t, to_class(s)) for t, s in examples]
    counts = dict(Counter(c for _, c in labeled))
    if len(labeled) < MIN_EXAMPLES:
        return None, Validation(False, "pochi_esempi", None, None, len(labeled), 0, counts)
    hold = [e for i, e in enumerate(labeled) if i % _HOLDOUT_EVERY == 0]
    train = [e for i, e in enumerate(labeled) if i % _HOLDOUT_EVERY != 0]
    if len(hold) < MIN_HOLDOUT:
        return None, Validation(False, "pochi_esempi", None, None, len(train), len(hold), counts)
    model = fit(train)
    hits = sum(1 for t, c in hold if max(model.probs(t).items(), key=lambda kv: kv[1])[0] == c)
    acc = hits / len(hold)
    baseline = max(Counter(c for _, c in hold).values()) / len(hold)
    if acc < baseline + MIN_GAIN:
        return None, Validation(False, "non_migliora", round(acc, 3), round(baseline, 3),
                                len(train), len(hold), counts)
    final = fit(labeled)                  # rifit su tutti gli esempi: più dati, stesso metodo
    return final, Validation(True, None, round(acc, 3), round(baseline, 3), len(train), len(hold), counts)

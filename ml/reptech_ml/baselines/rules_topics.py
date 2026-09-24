"""Baseline topic analysis a regole (stadio 1 della spec §3.3).

Stesso motore di matching di `app.metrics.themes` (keyword con lookaround, case-insensitive)
più esclusioni e conteggio: topic primario = più keyword distinte colpite, tie-break per
priorità e poi ordine del dizionario; nessun match → "__none__".
"""
from __future__ import annotations

import re

from reptech_ml.dictionaries import Topic
from reptech_ml.eval.metrics import NONE_TOPIC


def _alt(terms) -> re.Pattern | None:
    terms = sorted((t for t in terms if t), key=len, reverse=True)
    if not terms:
        return None
    body = "|".join(r"\s+".join(re.escape(w) for w in t.split()) for t in terms)
    return re.compile(r"(?<!\w)(?:" + body + r")(?!\w)", re.IGNORECASE | re.UNICODE)


class RulesTopicBaseline:
    task = "topic_rules"

    def __init__(self, topics: list[Topic], version: str = "baseline-rules@proxy-v1"):
        self.version = version
        self._rules = [(t, _alt(t.keywords), _alt(t.exclude)) for t in topics]

    def classify(self, text: str) -> tuple[str, float, list[str]]:
        scored = []
        for order, (topic, inc, exc) in enumerate(self._rules):
            t = exc.sub(" ", text) if exc else text          # le espressioni escluse non contano
            hits = sorted({m.group(0).lower() for m in inc.finditer(t)}) if inc else []
            if hits:
                scored.append((len(hits), topic.priority, -order, topic.id, hits))
        if not scored:
            return NONE_TOPIC, 0.0, []
        scored.sort(reverse=True)
        best = scored[0]
        total = sum(s[0] for s in scored)
        return best[3], best[0] / total, best[4]

    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]:
        out = []
        for text in texts:
            tid, conf, hits = self.classify(text or "")
            out.append({"topic": tid, "confidence": round(conf, 3),
                        "evidence": ("keyword: " + ", ".join(hits)) if hits else ""})
        return out

"""Topic analysis a regole sul Dizionario Tematico (stadio 1 della spec del motore AI §3.3).

Stesso motore di matching di `app.metrics.themes` (keyword con lookaround, case-insensitive) più
esclusioni e conteggio: topic primario = più keyword distinte colpite, tie-break per priorità e poi
ordine del dizionario; nessun match → NONE_TOPIC. Le keyword colpite sono l'evidenza (spiegabilità,
RF-WEB-DASH-NEWS-OBB-004).
"""
from __future__ import annotations

import re

from app.reptech.core.dictionaries import Topic

NONE_TOPIC = "__none__"


def _alt(terms) -> re.Pattern | None:
    terms = sorted((t for t in terms if t), key=len, reverse=True)
    if not terms:
        return None
    body = "|".join(r"\s+".join(re.escape(w) for w in t.split()) for t in terms)
    return re.compile(r"(?<!\w)(?:" + body + r")(?!\w)", re.IGNORECASE | re.UNICODE)


class RulesTopicClassifier:
    def __init__(self, topics: list[Topic]):
        self._rules = [(t, _alt(t.keywords), _alt(t.exclude)) for t in topics]

    def classify(self, text: str) -> tuple[str, float, list[str]]:
        """(topic primario, confidenza = quota di keyword distinte, keyword colpite)."""
        scored = []
        for order, (topic, inc, exc) in enumerate(self._rules):
            t = exc.sub(" ", text or "") if exc else (text or "")   # le espressioni escluse non contano
            hits = sorted({m.group(0).lower() for m in inc.finditer(t)}) if inc else []
            if hits:
                scored.append((len(hits), topic.priority, -order, topic.id, hits))
        if not scored:
            return NONE_TOPIC, 0.0, []
        scored.sort(reverse=True)
        best = scored[0]
        return best[3], best[0] / sum(s[0] for s in scored), best[4]

    def all_topics(self, text: str) -> list[str]:
        """Tutti i topic con almeno una keyword (primario incluso), nell'ordine del dizionario."""
        out = []
        for topic, inc, exc in self._rules:
            t = exc.sub(" ", text or "") if exc else (text or "")
            if inc and inc.search(t):
                out.append(topic.id)
        return out

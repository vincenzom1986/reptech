"""Baseline topic analysis a regole: involucro `Predictor` di `app.reptech.core.topics_rules`
(stesso classificatore usato dall'applicazione)."""
from __future__ import annotations

from app.reptech.core.dictionaries import Topic
from app.reptech.core.topics_rules import NONE_TOPIC, RulesTopicClassifier


class RulesTopicBaseline:
    task = "topic_rules"

    def __init__(self, topics: list[Topic], version: str = "baseline-rules@proxy-v1"):
        self.version = version
        self._clf = RulesTopicClassifier(topics)

    def classify(self, text: str) -> tuple[str, float, list[str]]:
        return self._clf.classify(text)

    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]:
        out = []
        for text in texts:
            tid, conf, hits = self.classify(text or "")
            out.append({"topic": tid, "confidence": round(conf, 3),
                        "evidence": ("keyword: " + ", ".join(hits)) if hits else ""})
        return out

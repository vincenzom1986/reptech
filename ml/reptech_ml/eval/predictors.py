"""Interfaccia comune dei modelli valutati dall'harness (e usati dal playground / in RDI).

Un Predictor riceve i testi (colonna 1 del file) e le colonne aggiuntive per riga, e restituisce
un dict per riga con i campi del proprio task:

- sentiment:   {"sentiment": <classe>, "score": float, "evidence": str}
- topic_rules: {"topic": <id | "__none__">, "confidence": float, "evidence": str}
- topic_unsup: {"topic": <int|str>, "evidence": str}  + attributo `topics_words` dopo predict
"""
from __future__ import annotations

from typing import Callable, Protocol

TASKS = ("sentiment", "topic_rules", "topic_unsup")


class Predictor(Protocol):
    task: str
    version: str

    def predict(self, texts: list[str], extra: list[dict]) -> list[dict]: ...


class FakePredictor:
    """Predictor deterministico per i test: `fn(text, extra) -> dict`."""

    def __init__(self, task: str, fn: Callable[[str, dict], dict], version: str = "fake@0",
                 topics_words: dict | None = None):
        if task not in TASKS:
            raise ValueError(task)
        self.task, self.fn, self.version = task, fn, version
        self.topics_words: dict = topics_words or {}
        self.calls = 0

    def predict(self, texts, extra):
        self.calls += 1
        return [self.fn(t, e) for t, e in zip(texts, extra)]

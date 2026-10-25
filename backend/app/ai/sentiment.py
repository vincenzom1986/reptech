"""Scoring del sentiment via LLM per le righe che ne sono prive (import Apify & co.)."""
import json
import re
from typing import Protocol

from app.ingest.ai.llm import complete

_MAX_TEXT_CHARS = 300


class SentimentScorer(Protocol):
    def score(self, texts: list[str], *, model: str | None = None,
              db=None, org_id=None) -> list[float] | None: ...


def build_messages(texts: list[str]) -> list[dict]:
    numbered = "\n".join(f"{i + 1}. {t[:_MAX_TEXT_CHARS]}" for i, t in enumerate(texts))
    system = ("Sei un analista di social listening. Per OGNI testo assegna un punteggio di "
              "sentiment da -1.0 (molto negativo) a 1.0 (molto positivo), 0 se neutro. "
              f"Rispondi SOLO con un array JSON di {len(texts)} numeri, nell'ordine dei testi. "
              "Nessun altro testo.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": numbered}]


_build_messages = build_messages  # nome storico (test e import esistenti)


class LiteLLMSentimentScorer:
    @staticmethod
    def _parse(out: str, n: int) -> list[float] | None:
        m = re.search(r"\[.*?\]", out or "", re.DOTALL)
        if not m:
            return None
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(arr, list) or len(arr) != n:
            return None
        try:
            return [max(-1.0, min(1.0, float(x))) for x in arr]
        except (TypeError, ValueError):
            return None

    def score(self, texts: list[str], *, model: str | None = None,
              db=None, org_id=None) -> list[float] | None:
        out = complete(build_messages(texts), model=model, db=db, org_id=org_id)
        return self._parse(out, len(texts))


class FakeSentimentScorer:
    def __init__(self, value: float = 0.5, fail: bool = False):
        self.value, self.fail = value, fail

    def score(self, texts, *, model=None, db=None, org_id=None):
        return None if self.fail else [self.value] * len(texts)


def get_sentiment_scorer() -> SentimentScorer:
    return LiteLLMSentimentScorer()

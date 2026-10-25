"""Stima LLM della fascia d'età dell'autore (Fase 2, affinamento dei top-N per interazioni)."""
import json
import re
from typing import Protocol

from app.ingest.ai.llm import complete

_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]
_MAX_TEXT_CHARS = 600


class AgeEstimator(Protocol):
    def estimate(self, profiles: list[dict], *, model: str | None = None,
                 db=None, org_id=None) -> list[dict] | None: ...


def build_messages(profiles: list[dict]) -> list[dict]:
    lines = []
    for i, p in enumerate(profiles):
        ch = p.get("channel") or "?"
        txt = (p.get("text") or "")[:_MAX_TEXT_CHARS]
        lines.append(f"{i + 1}. [canale: {ch}] {txt}")
    system = ("Sei un analista di social listening. Per OGNI autore stima la fascia d'età più "
              f"probabile SOLO tra: {', '.join(_BANDS)}. È una stima di cluster basata su canale, "
              "slang, registro linguistico e temi di vita; NON inventare, non usare altre fasce. "
              f"Rispondi SOLO con un array JSON di {len(profiles)} oggetti "
              '{"band": "<una delle fasce>", "confidence": <0.0-1.0>}, nell\'ordine degli autori. '
              "Nessun altro testo.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": "\n".join(lines)}]


_build_messages = build_messages  # nome storico (test e import esistenti)


class LiteLLMAgeEstimator:
    @staticmethod
    def _parse(out: str, n: int) -> list[dict] | None:
        m = re.search(r"\[.*?\]", out or "", re.DOTALL)
        if not m:
            return None
        try:
            arr = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
        if not isinstance(arr, list) or len(arr) != n:
            return None
        res = []
        for it in arr:
            if not isinstance(it, dict) or it.get("band") not in _BANDS:
                return None
            try:
                conf = max(0.0, min(1.0, float(it.get("confidence"))))
            except (TypeError, ValueError):
                return None
            res.append({"band": it["band"], "confidence": conf})
        return res

    def estimate(self, profiles: list[dict], *, model: str | None = None,
                 db=None, org_id=None) -> list[dict] | None:
        out = complete(build_messages(profiles), model=model, db=db, org_id=org_id)
        return self._parse(out, len(profiles))


class FakeAgeEstimator:
    def __init__(self, band: str = "25-34", confidence: float = 0.8, fail: bool = False):
        self.band, self.confidence, self.fail = band, confidence, fail

    def estimate(self, profiles, *, model=None, db=None, org_id=None):
        return None if self.fail else [{"band": self.band, "confidence": self.confidence}] * len(profiles)


def get_age_estimator() -> AgeEstimator:
    return LiteLLMAgeEstimator()

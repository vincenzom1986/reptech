from __future__ import annotations

import json
import re
from typing import Callable, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_MAX_BULLETS = 8


def _coerce(data: object) -> dict:
    out = {"headline": "", "bullets": []}
    if not isinstance(data, dict):
        return out
    out["headline"] = str(data.get("headline") or "").strip()
    bullets = data.get("bullets")
    if isinstance(bullets, list):
        clean = []
        for b in bullets:
            s = str(b if b is not None else "").strip()
            if s:
                clean.append(s)
            if len(clean) >= _MAX_BULLETS:
                break
        out["bullets"] = clean
    return out


def _parse(raw: str) -> dict:
    match = _JSON_BLOCK.search(raw or "")
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    return _coerce(data)


def _build_messages(signals: dict) -> list[dict]:
    system = (
        "Sei un analista di social/web listening. Scrivi un EXECUTIVE SUMMARY in ITALIANO "
        "basato ESCLUSIVAMENTE sui segnali forniti (metriche pre-calcolate della dashboard). "
        "NON inventare numeri e non aggiungere dati non presenti; ignora i segnali assenti o nulli. "
        "Produci 1 headline (una frase, la sintesi principale) e 4-6 bullet, ciascuno ancorato "
        "a un segnale (volume/momentum, sentiment, un picco, un indice, un tema, un canale). "
        "Conciso, adatto a un dirigente. "
        'Rispondi SOLO con JSON: {"headline": "...", "bullets": ["...", "..."]}'
    )
    user = "Segnali JSON:\n" + json.dumps(signals, ensure_ascii=False, default=str)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class ExecutiveSummaryGenerator(Protocol):
    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict: ...


class LiteLLMExecutiveSummaryGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete
        return complete

    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        raw = self._complete_fn()(_build_messages(signals), model=model, db=db, org_id=org_id)
        return _parse(raw)


class FakeExecutiveSummaryGenerator:
    def __init__(self, result: dict) -> None:
        self._result = result

    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        return _coerce(self._result)


def get_executive_summary_generator() -> ExecutiveSummaryGenerator:
    return LiteLLMExecutiveSummaryGenerator()

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Callable, Protocol

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class InsightGenerator(Protocol):
    def generate(self, digest: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict: ...


def _empty() -> dict:
    return {"summary": "", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}


def _coerce(data: object) -> dict:
    out = _empty()
    if not isinstance(data, dict):
        return out
    out["summary"] = str(data.get("summary") or "")
    for key in ("themes", "anomalies"):
        items = data.get(key)
        coerced = []
        if isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    coerced.append({
                        "title": str(it.get("title") or ""),
                        "detail": str(it.get("detail") or ""),
                        "evidence": str(it.get("evidence") or ""),
                    })
        out[key] = coerced
    items = data.get("recommendations")
    coerced = []
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict):
                coerced.append({
                    "title": str(it.get("title") or ""),
                    "detail": str(it.get("detail") or ""),
                })
    out["recommendations"] = coerced
    caveats = data.get("caveats")
    out["caveats"] = [str(c) for c in caveats] if isinstance(caveats, list) else []
    return out


def insight_prompt(digest: dict) -> str:
    return (
        "Sei un analista di social listening. Scrivi un report in ITALIANO basato ESCLUSIVAMENTE "
        "sui dati forniti (metriche pre-calcolate e un campione di testi reali). NON inventare numeri.\n"
        "Cita le evidenze: in 'evidence' metti un numero del digest o una breve citazione dal campione.\n"
        f"Digest JSON:\n{json.dumps(digest, ensure_ascii=False, default=str)}\n\n"
        "Rispondi SOLO con un oggetto JSON con questa forma esatta:\n"
        '{"summary": "...", "themes": [{"title","detail","evidence"}], '
        '"anomalies": [{"title","detail","evidence"}], '
        '"recommendations": [{"title","detail"}], "caveats": ["..."]}'
    )


def build_insight_messages(digest: dict) -> list[dict]:
    """Messaggi della sintesi AI: usati dall'azione vera E dalla stima del costo."""
    return [{"role": "user", "content": insight_prompt(digest)}]


class FakeInsightGenerator:
    def __init__(self, result: dict) -> None:
        self._result = result

    def generate(self, digest: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        return _coerce(self._result)


class LiteLLMInsightGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, digest: dict) -> str:
        return insight_prompt(digest)

    def generate(self, digest: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict:
        raw = self._complete_fn()(
            build_insight_messages(digest),
            model=model, db=db, org_id=org_id,
        )
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce(data)


def get_insight_generator() -> InsightGenerator:
    return LiteLLMInsightGenerator()

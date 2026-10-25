from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Callable, Protocol

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index
from app.metrics.insights import detect_peaks, post_type_breakdown, sentiment_over_time, weekly_volume
from app.metrics.themes import theme_breakdown


def build_qa_context(rows: list[dict], config: dict, taxonomy: list[dict] | None = None) -> dict:
    summary = summarize(rows)
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    ctx: dict = {
        "totals": {
            "mentions": summary["total_mentions"],
            "reach": summary["total_reach"],
            "engagement": summary["total_engagement"],
            "interactions": summary["total_interactions"],
        },
        "sentiment_breakdown": summary["sentiment_breakdown"],
        "trend": summary["trend"],
        "channel_breakdown": summary["channel_breakdown"],
        "top_authors": summary["top_authors"][:10],
        "top_posts": [
            {k: p.get(k) for k in ("author_handle", "text", "reach", "sentiment")}
            for p in summary["top_posts"][:5]
        ],
        "conversation_types": post_type_breakdown(rows),
        "sentiment_over_time": sentiment_over_time(rows),
        "weekly_volume": weekly_volume(rows),
        "peaks": detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0))),
        "visibility_index": vis["value"],
        "reputational_index": rep["value"],
    }
    if taxonomy:
        ctx["themes"] = theme_breakdown(rows, None, taxonomy, config)["themes"]
    return ctx


_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class AskGenerator(Protocol):
    def extract_filter(self, question: str, channels: list[str], date_min: str | None,
                       date_max: str | None, model: str | None = None,
                       db: "Session | None" = None, org_id: int | None = None) -> dict: ...
    def answer(self, question: str, context: dict, model: str | None = None,
               db: "Session | None" = None, org_id: int | None = None) -> str: ...


def _coerce_filter(data: object) -> dict:
    out: dict = {"from": None, "to": None, "channel": None, "brands": []}
    if isinstance(data, dict):
        for k in ("from", "to", "channel"):
            v = data.get(k)
            out[k] = str(v) if v not in (None, "") else None
        raw_brands = data.get("brands")
        if isinstance(raw_brands, list):
            out["brands"] = [b.strip() for b in raw_brands if isinstance(b, str) and b.strip()]
    return out


def build_extract_messages(question: str, channels: list[str], date_min: str | None,
                           date_max: str | None) -> list[dict]:
    """1ª chiamata di «Chiedi ai dati» (filtro): usata dall'azione vera E dalla stima."""
    prompt = (
        "Estrai un filtro temporale e di canale dalla domanda su un dataset di social listening. "
        f"Canali disponibili: {json.dumps(channels, ensure_ascii=False)}. "
        f"Intervallo date del dataset: da {date_min} a {date_max}. "
        "Se la domanda non indica un periodo o un canale, lascia i campi a null. "
        "Usa SOLO canali dalla lista. Date in formato YYYY-MM-DD. "
        "Elenca anche i BRAND/entità che la domanda mette a confronto in 'brands' (lista di nomi); "
        "lista vuota se non è un confronto tra brand.\n"
        f"Domanda: {question}\n"
        'Rispondi SOLO con JSON: {"from": "YYYY-MM-DD"|null, "to": "YYYY-MM-DD"|null, "channel": "..."|null, "brands": ["..."]}'
    )
    return [{"role": "user", "content": prompt}]


def build_answer_messages(question: str, context: dict) -> list[dict]:
    """2ª chiamata di «Chiedi ai dati» (risposta): usata dall'azione vera E dalla stima."""
    prompt = (
        "Sei un analista di social listening. Rispondi alla domanda in ITALIANO usando ESCLUSIVAMENTE "
        "i fatti pre-calcolati forniti. NON inventare numeri. Cita i numeri che usi. "
        "Se il dato richiesto non è nei fatti, dillo esplicitamente.\n"
        f"Fatti (JSON):\n{json.dumps(context, ensure_ascii=False, default=str)}\n\n"
        f"Domanda: {question}"
    )
    return [{"role": "user", "content": prompt}]


class FakeAskGenerator:
    def __init__(self, filter: dict | None = None, answer: str = "risposta fake") -> None:
        self._filter = filter or {"from": None, "to": None, "channel": None}
        self._answer = answer
        self.calls: list[str] = []

    def extract_filter(self, question, channels, date_min, date_max, model=None,
                       db=None, org_id=None) -> dict:
        self.calls.append("extract")
        return _coerce_filter(self._filter)

    def answer(self, question, context, model=None, db=None, org_id=None) -> str:
        self.calls.append("answer")
        return self._answer


class LiteLLMAskGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def extract_filter(self, question, channels, date_min, date_max, model=None,
                       db=None, org_id=None) -> dict:
        raw = self._complete_fn()(build_extract_messages(question, channels, date_min, date_max),
                                  model=model, db=db, org_id=org_id)
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce_filter(data)

    def answer(self, question, context, model=None, db=None, org_id=None) -> str:
        return self._complete_fn()(build_answer_messages(question, context),
                                  model=model, db=db, org_id=org_id) or ""

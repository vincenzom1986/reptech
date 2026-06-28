from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Callable, Protocol

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from app.metrics.aggregate import _bucket_sentiment

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_SAMPLE_TRUNC = 280
_NORM_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+|@\w+")


class ThemeGenerator(Protocol):
    def generate(self, sample: list[dict], model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> list[dict]: ...


def _norm_text(t: str) -> str:
    t = _URL_RE.sub("", (t or "").lower())
    return _NORM_RE.sub(" ", t).strip()


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "tema"


def _coerce_taxonomy(data: object) -> list[dict]:
    items = data.get("themes") if isinstance(data, dict) else data
    out: list[dict] = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or "").strip()
        kws = it.get("keywords")
        keywords = [str(k).strip() for k in kws if str(k).strip()] if isinstance(kws, list) else []
        if not name or not keywords:
            continue
        tid = str(it.get("id") or "").strip() or _slug(name)
        out.append({
            "id": tid, "name": name,
            "description": str(it.get("description") or ""),
            "keywords": keywords,
        })
    return out


def sample_for_taxonomy(rows: list[dict], cap: int = 400) -> list[dict]:
    """Campione stratificato: mix per bucket sentiment, alta reach prima, testo troncato."""
    # Near-dedup: mantieni il primo per testo normalizzato
    seen: set[str] = set()
    deduped = []
    for r in rows:
        key = _norm_text(r.get("text") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    rows = deduped

    buckets: dict[str, list[dict]] = {"negative": [], "positive": [], "neutral": [], "unknown": []}
    for r in sorted(rows, key=lambda r: -float(r.get("reach") or 0)):
        if r.get("text"):
            buckets[_bucket_sentiment(r.get("sentiment"))].append(r)
    out: list[dict] = []
    idx = {k: 0 for k in buckets}
    order = ("negative", "positive", "neutral", "unknown")
    while len(out) < cap and any(idx[k] < len(buckets[k]) for k in buckets):
        for k in order:
            if len(out) >= cap:
                break
            if idx[k] < len(buckets[k]):
                r = buckets[k][idx[k]]
                idx[k] += 1
                out.append({"text": (r.get("text") or "")[:_SAMPLE_TRUNC]})
    return out


class FakeThemeGenerator:
    def __init__(self, themes: list[dict]) -> None:
        self._themes = themes

    def generate(self, sample: list[dict], model: str | None = None,
                 db=None, org_id=None) -> list[dict]:
        return _coerce_taxonomy({"themes": self._themes})


class LiteLLMThemeGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, sample: list[dict]) -> str:
        texts = [s["text"] for s in sample]
        return (
            "Sei un analista di social listening. Dai testi seguenti individua 8-15 TEMI di business "
            "ricorrenti (argomenti di cui si parla), in ITALIANO. Per ogni tema fornisci: un id breve "
            "(slug minuscolo), un nome leggibile, una descrizione di una frase, e 5-12 keyword/frasi-chiave "
            "(lemmi e varianti, italiano e inglese) utili a riconoscere il tema nei testi. "
            "IGNORA frasi promozionali/marketing ripetute (sconti, codici, call-to-action) e i claim "
            "pubblicitari: NON sono temi. Individua argomenti di DISCUSSIONE reale tra le persone. "
            "Basati SOLO sui testi forniti.\n"
            f"Testi (campione):\n{json.dumps(texts, ensure_ascii=False)}\n\n"
            'Rispondi SOLO con JSON: {"themes":[{"id","name","description","keywords":[...]}]}'
        )

    def generate(self, sample: list[dict], model: str | None = None,
                 db=None, org_id=None) -> list[dict]:
        raw = self._complete_fn()(
            [{"role": "user", "content": self._build_prompt(sample)}],
            model=model, db=db, org_id=org_id,
        )
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce_taxonomy(data)

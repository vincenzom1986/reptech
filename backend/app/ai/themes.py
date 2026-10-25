from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Callable, Protocol

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

from app.metrics.aggregate import _bucket_sentiment
from app.metrics.dedup import norm_text

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_SAMPLE_TRUNC = 280
_KEYWORD_MIN_LEN = 4
_GENERIC_MAX_SHARE = 0.5
_MIN_SAMPLE_FOR_SHARE = 50
_COVERAGE_CAP = 2000


def brand_terms(tracked_brands: list[dict] | None) -> set[str]:
    terms: set[str] = set()
    for b in tracked_brands or []:
        for term in [b.get("name"), *(b.get("keywords") or [])]:
            if term and str(term).strip():
                terms.add(str(term).strip().lower())
    return terms


def _is_brand_keyword(keyword: str, terms: set[str]) -> bool:
    kw = keyword.lower()
    for term in terms:
        if kw == term:
            return True
        if re.search(r"(?<!\w)%s(?!\w)" % re.escape(kw), term) or re.search(r"(?<!\w)%s(?!\w)" % re.escape(term), kw):
            return True
    return False


def _strided(texts: list[str], cap: int = _COVERAGE_CAP) -> list[str]:
    if len(texts) <= cap:
        return texts
    step = len(texts) / cap
    return [texts[int(i * step)] for i in range(cap)]


def prune_generic_keywords(taxonomy: list[dict], sample: list[dict],
                           tracked_brands: list[dict] | None,
                           max_share: float = _GENERIC_MAX_SHARE,
                           corpus_texts: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Drop keywords that cannot discriminate a theme: shorter than 4 chars ('AI' is also the
    Italian preposition 'ai'), brand terms of the project, or matching more than `max_share`
    of the corpus (an evenly strided subset of `corpus_texts`, else the LLM sample — the
    sample is stratified by sentiment/reach and under-represents frequent words).
    Themes left without keywords are removed."""
    terms = brand_terms(tracked_brands)
    texts = _strided([t or "" for t in corpus_texts]) if corpus_texts else [s.get("text") or "" for s in sample]
    check_share = len(texts) >= _MIN_SAMPLE_FOR_SHARE
    pruned: list[dict] = []
    dropped: list[dict] = []
    for theme in taxonomy:
        kept: list[str] = []
        for kw in theme.get("keywords", []):
            k = kw.strip()
            if _is_brand_keyword(k, terms):
                dropped.append({"theme": theme["id"], "keyword": kw, "reason": "brand"})
                continue
            if len(k) < _KEYWORD_MIN_LEN:
                dropped.append({"theme": theme["id"], "keyword": kw, "reason": "too_short"})
                continue
            if check_share:
                pat = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(k), re.IGNORECASE | re.UNICODE)
                share = sum(1 for t in texts if pat.search(t)) / len(texts)
                if share > max_share:
                    dropped.append({"theme": theme["id"], "keyword": kw, "reason": "generic",
                                    "share": round(share, 2)})
                    continue
            kept.append(kw)
        if kept:
            pruned.append({**theme, "keywords": kept})
    return pruned, dropped


class ThemeGenerator(Protocol):
    def generate(self, sample: list[dict], model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None,
                 exclude_terms: list[str] | None = None) -> list[dict]: ...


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
        key = norm_text(r.get("text") or "")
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


def taxonomy_prompt(sample: list[dict], exclude_terms: list[str] | None = None) -> str:
    texts = [s["text"] for s in sample]
    excluded = ""
    if exclude_terms:
        excluded = ("NON usare come keyword il brand monitorato né le sue varianti "
                    f"({', '.join(exclude_terms)}): compaiono ovunque e non distinguono un tema. ")
    return (
        "Sei un analista di social listening. Dai testi seguenti individua 8-15 TEMI di business "
        "ricorrenti (argomenti di cui si parla), in ITALIANO. I temi devono essere SPECIFICI e "
        "mutuamente esclusivi: ogni testo dovrebbe ricadere in un solo tema. Per ogni tema fornisci: "
        "un id breve (slug minuscolo), un nome leggibile, una descrizione di una frase, e 5-12 "
        "keyword/frasi-chiave (lemmi e varianti, italiano e inglese) utili a riconoscere il tema nei testi. "
        "Ogni keyword deve avere almeno 4 lettere ed essere distintiva: niente sigle di 2-3 lettere, "
        "niente parole generiche che compaiono nella maggior parte dei testi. "
        f"{excluded}"
        "IGNORA frasi promozionali/marketing ripetute (sconti, codici, call-to-action) e i claim "
        "pubblicitari: NON sono temi. Individua argomenti di DISCUSSIONE reale tra le persone. "
        "Basati SOLO sui testi forniti.\n"
        f"Testi (campione):\n{json.dumps(texts, ensure_ascii=False)}\n\n"
        'Rispondi SOLO con JSON: {"themes":[{"id","name","description","keywords":[...]}]}'
    )


def build_taxonomy_messages(sample: list[dict], exclude_terms: list[str] | None = None) -> list[dict]:
    """Messaggi della generazione dei temi: usati dall'azione vera E dalla stima del costo."""
    return [{"role": "user", "content": taxonomy_prompt(sample, exclude_terms)}]


class FakeThemeGenerator:
    def __init__(self, themes: list[dict]) -> None:
        self._themes = themes

    def generate(self, sample: list[dict], model: str | None = None,
                 db=None, org_id=None, exclude_terms: list[str] | None = None) -> list[dict]:
        return _coerce_taxonomy({"themes": self._themes})


class LiteLLMThemeGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def _build_prompt(self, sample: list[dict], exclude_terms: list[str] | None = None) -> str:
        return taxonomy_prompt(sample, exclude_terms)

    def generate(self, sample: list[dict], model: str | None = None,
                 db=None, org_id=None, exclude_terms: list[str] | None = None) -> list[dict]:
        raw = self._complete_fn()(
            build_taxonomy_messages(sample, exclude_terms),
            model=model, db=db, org_id=org_id,
        )
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce_taxonomy(data)

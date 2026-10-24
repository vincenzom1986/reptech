from __future__ import annotations

from app.metrics.aggregate import summarize
from app.metrics.insights import is_noise_post, word_cloud
from app.metrics.themes import assign_themes

_EXAMPLE_MAXLEN = 140


def _truncate(text: str | None) -> str | None:
    if not text:
        return None
    t = text.strip()
    return t if len(t) <= _EXAMPLE_MAXLEN else t[:_EXAMPLE_MAXLEN].rstrip() + "…"


def _drivers_and_examples(brand_rows: list[dict], brand_name: str) -> tuple[dict, dict]:
    """Termini dominanti (word_cloud, esclusi i token del nome brand) e post di esempio
    nei sottoinsiemi negativo (<-0.33) e positivo (>0.33) delle righe del brand."""
    exclude = set(brand_name.lower().split())
    neg = [r for r in brand_rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    pos = [r for r in brand_rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]

    def terms(rs: list[dict]) -> list[str]:
        return [t["term"] for t in word_cloud(rs, top_n=6) if t["term"] not in exclude][:3]

    # Esempi: prima i post puliti (autore reale, dominio e testo non spam), poi il resto.
    neg_clean = [r for r in neg if not is_noise_post(r)] or neg
    pos_clean = [r for r in pos if not is_noise_post(r)] or pos
    neg_ex = min(neg_clean, key=lambda r: (r["sentiment"], -(r.get("reach") or 0))) if neg_clean else None
    pos_ex = max(pos_clean, key=lambda r: (r["sentiment"], r.get("reach") or 0)) if pos_clean else None
    drivers = {"negative": terms(neg), "positive": terms(pos)}
    examples = {"negative": _truncate(neg_ex["text"]) if neg_ex else None,
                "positive": _truncate(pos_ex["text"]) if pos_ex else None}
    return drivers, examples


def _as_entries(brands: list) -> list[dict]:
    """Normalizza l'input in entries per assign_themes: un nome semplice diventa
    un brand con quella sola keyword; un dict {name, keywords} passa com'e'."""
    entries: list[dict] = []
    for i, b in enumerate(brands):
        if isinstance(b, dict):
            entries.append({"id": f"brand{i}", "name": b["name"], "keywords": list(b["keywords"])})
        else:
            entries.append({"id": f"brand{i}", "name": b, "keywords": [b]})
    return entries


def brand_comparison(rows: list[dict], brands: list) -> list[dict]:
    """Confronto per brand: volume, share of voice, sentiment, driver e post di esempio del sentiment.
    Match a confine di parola sul testo (riuso assign_themes); un post che cita più brand
    conta per ognuno. La SoV è la quota sul totale dei volumi dei brand (somma 100%).
    `brands` accetta sia nomi semplici (list[str]) sia oggetti {name, keywords}."""
    if not brands:
        return []
    entries = _as_entries(brands)
    by_brand, _ = assign_themes(rows, entries)
    out: list[dict] = []
    for e in entries:
        brand_rows = by_brand.get(e["id"], [])
        s = summarize(brand_rows)
        drivers, examples = _drivers_and_examples(brand_rows, e["name"])
        out.append({
            "brand": e["name"],
            "volume": s["total_mentions"],
            "sentiment": s["sentiment_breakdown"],
            "drivers": drivers,
            "examples": examples,
        })
    total = sum(o["volume"] for o in out)
    for o in out:
        o["share_of_voice"] = round(o["volume"] / total * 100, 1) if total else 0.0
    out.sort(key=lambda o: (-o["volume"], o["brand"]))
    return out

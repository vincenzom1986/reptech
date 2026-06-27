from __future__ import annotations

from app.metrics.aggregate import summarize
from app.metrics.themes import assign_themes


def brand_comparison(rows: list[dict], brands: list[str]) -> list[dict]:
    """Confronto per brand: volume, share of voice, sentiment.
    Match a confine di parola sul testo (riuso assign_themes); un post che cita più brand
    conta per ognuno. La SoV è la quota sul totale dei volumi dei brand (somma 100%)."""
    if not brands:
        return []
    entries = [{"id": f"brand{i}", "name": b, "keywords": [b]} for i, b in enumerate(brands)]
    by_brand, _ = assign_themes(rows, entries)
    out: list[dict] = []
    for e in entries:
        s = summarize(by_brand.get(e["id"], []))
        out.append({
            "brand": e["name"],
            "volume": s["total_mentions"],
            "sentiment": s["sentiment_breakdown"],
        })
    total = sum(o["volume"] for o in out)
    for o in out:
        o["share_of_voice"] = round(o["volume"] / total * 100, 1) if total else 0.0
    out.sort(key=lambda o: (-o["volume"], o["brand"]))
    return out

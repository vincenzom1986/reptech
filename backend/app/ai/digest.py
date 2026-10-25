from __future__ import annotations

from app.metrics.aggregate import daily_visibility_components, interactions, summarize
from app.metrics.indices import reputational_impact_index, visibility_index

_TEXT_TRUNC = 280


def _bucket(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def select_text_sample(rows: list[dict], per_bucket: int = 3, top: int = 5, cap: int = 20) -> list[dict]:
    chosen: dict = {}
    for r in sorted(rows, key=lambda r: -float(r.get("reach") or 0)):
        if r.get("text") and r.get("id") not in chosen:
            chosen[r["id"]] = r
        if len(chosen) >= top:
            break
    counts = {"positive": 0, "neutral": 0, "negative": 0}
    for r in rows:
        b = _bucket(r.get("sentiment"))
        if b in counts and counts[b] < per_bucket and r.get("text") and r.get("id") not in chosen:
            chosen[r["id"]] = r
            counts[b] += 1
    out = []
    for r in list(chosen.values())[:cap]:
        out.append({
            "id": r.get("id"), "author_handle": r.get("author_handle"),
            "text": (r.get("text") or "")[:_TEXT_TRUNC], "sentiment": r.get("sentiment"),
            "reach": r.get("reach"), "channel": r.get("channel"), "published_at": r.get("published_at"),
        })
    return out


def build_digest(rows: list[dict], config: dict) -> dict:
    summary = summarize(rows)
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    return {
        "totals": {
            "mentions": summary["total_mentions"],
            "reach": summary["total_reach"],
            "engagement": round(sum(interactions(r) for r in rows), 4),
        },
        "sentiment_breakdown": summary["sentiment_breakdown"],
        "trend": summary["trend"],
        "channel_breakdown": summary["channel_breakdown"],
        "top_authors": summary["top_authors"],
        "top_posts": [
            {k: p.get(k) for k in ("author_handle", "text", "reach", "sentiment")}
            for p in summary["top_posts"]
        ],
        "visibility_index": vis["value"],
        "reputational_index": {
            "value": rep["value"], "coverage": rep["coverage"], "fallbacks": rep["fallbacks"],
        },
        "text_sample": select_text_sample(rows),
    }

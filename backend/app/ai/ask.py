from __future__ import annotations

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

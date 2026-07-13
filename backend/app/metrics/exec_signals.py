from __future__ import annotations

_WINDOW_KEYS = ("from", "to", "channel", "brand", "exclude_spam", "exclude_duplicates")


def _pct(part, total) -> float:
    return round(100.0 * float(part) / float(total), 1) if total else 0.0


def _peak(d):
    if not d:
        return None
    return {"week_start": d.get("week_start"), "theme": d.get("theme")}


def _movers(items):
    return [{"name": m.get("name"), "delta_volume_pct": m.get("delta_volume_pct"),
             "volume": m.get("volume")} for m in (items or [])[:3]]


def compress_signals(*, filters: dict, summary: dict, momentum: dict, indices: dict) -> dict:
    """Comprime gli output dei pannelli Dashboard in un digest compatto per l'LLM.
    Tutti i numeri vengono dai pannelli (parità con lo schermo); nessun ricalcolo.
    Difensivo su chiavi mancanti (needs_generation, extremes None, filtri senza periodo)."""
    sb = summary.get("sentiment_breakdown") or {}
    total = summary.get("total_mentions") or 0
    kpis = [{"key": k.get("key"), "label": k.get("label"), "kind": k.get("kind"),
             "current": k.get("current"), "delta": k.get("delta")}
            for k in (momentum.get("kpis") or [])]
    movers = momentum.get("movers") or {}
    we = summary.get("weekly_extremes") or {}
    se = summary.get("sentiment_extremes") or {}
    channels = sorted((summary.get("channel_breakdown") or []),
                      key=lambda c: -(c.get("volume") or 0))[:5]
    vis = indices.get("visibility") or {}
    rep = indices.get("reputational_impact") or {}
    return {
        "window": {k: filters.get(k) for k in _WINDOW_KEYS},
        "totals": {"mentions": total, "interactions": summary.get("total_interactions")},
        "sentiment_split": {
            "positive_pct": _pct(sb.get("positive", 0), total),
            "neutral_pct": _pct(sb.get("neutral", 0), total),
            "negative_pct": _pct(sb.get("negative", 0), total),
        },
        "momentum": {"kpis": kpis, "themes_rising": _movers(movers.get("rising")),
                     "themes_falling": _movers(movers.get("falling"))},
        "indices": {"visibility": {"value": vis.get("value"), "delta": vis.get("delta")},
                    "reputational": {"value": rep.get("value"), "delta": rep.get("delta"),
                                     "coverage": rep.get("coverage")}},
        "peaks": {"volume": _peak(we.get("max")),
                  "sentiment_positive": _peak(se.get("positive")),
                  "sentiment_negative": _peak(se.get("negative"))},
        "top_channels": [{"channel": c.get("channel"), "volume": c.get("volume"),
                          "sentiment": c.get("sentiment")} for c in channels],
    }


def signals_have_data(signals: dict) -> bool:
    return bool((signals.get("totals") or {}).get("mentions"))

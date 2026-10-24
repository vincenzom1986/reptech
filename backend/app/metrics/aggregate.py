from __future__ import annotations

from collections import defaultdict


def _bucket_sentiment(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value > 0.33:
        return "positive"
    if value < -0.33:
        return "negative"
    return "neutral"


def _num(value) -> float:
    return float(value) if value is not None else 0.0


def interactions(row: dict) -> float:
    """Engagement derivato (hybrid): somma dei componenti se almeno uno è
    presente (non-None, anche 0); altrimenti fallback al campo aggregato `engagement`."""
    if any(row.get(k) is not None for k in ("likes", "comments", "shares")):
        return _num(row.get("likes")) + _num(row.get("comments")) + _num(row.get("shares"))
    return _num(row.get("engagement"))


def _day(row: dict) -> str | None:
    pub = row.get("published_at")
    return pub[:10] if pub else None


def summarize(rows: list[dict], top_n: int = 10) -> dict:
    total_reach = sum(int(_num(r.get("reach"))) for r in rows)
    total_engagement = round(sum(_num(r.get("engagement")) for r in rows), 4)
    total_interactions = round(sum(interactions(r) for r in rows))

    sentiment_breakdown = {"positive": 0, "neutral": 0, "negative": 0, "unknown": 0}
    for r in rows:
        sentiment_breakdown[_bucket_sentiment(r.get("sentiment"))] += 1

    trend_acc: dict[str, list[float]] = defaultdict(lambda: [0, 0.0, 0])  # volume, sentiment_sum, sentiment_count
    for r in rows:
        day = _day(r)
        if day is None:
            continue
        acc = trend_acc[day]
        acc[0] += 1
        if r.get("sentiment") is not None:
            acc[1] += float(r["sentiment"])
            acc[2] += 1
    trend = [
        {"date": day, "volume": v, "avg_sentiment": round(s / c, 4) if c else None}
        for day, (v, s, c) in sorted(trend_acc.items())
    ]

    channel_acc: dict = defaultdict(lambda: {"volume": 0, "pos": 0, "neu": 0, "neg": 0})
    for r in rows:
        ch = r.get("channel")
        channel_acc[ch]["volume"] += 1
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            channel_acc[ch]["pos"] += 1
        elif b == "negative":
            channel_acc[ch]["neg"] += 1
        elif b == "neutral":
            channel_acc[ch]["neu"] += 1
        # "unknown" (sentiment None) non conta in nessun bucket
    channel_breakdown = [
        {"channel": ch, "volume": v["volume"],
         "sentiment": {"pos": v["pos"], "neu": v["neu"], "neg": v["neg"]}}
        for ch, v in sorted(channel_acc.items(), key=lambda kv: (-kv[1]["volume"], str(kv[0])))
    ]

    from app.metrics.insights import is_placeholder_handle  # import locale: evita ciclo aggregate<->insights
    author_acc: dict = defaultdict(lambda: [0, 0])  # volume, reach
    for r in rows:
        handle = r.get("author_handle")
        if handle is None or is_placeholder_handle(handle):
            continue
        a = author_acc[handle]
        a[0] += 1
        a[1] += int(_num(r.get("reach")))
    top_authors = [
        {"author_handle": h, "volume": v, "reach": reach}
        for h, (v, reach) in sorted(author_acc.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))
    ][:top_n]

    from app.metrics.insights import is_noise_post  # insights imports this module

    ranked = sorted(rows, key=lambda r: (-int(_num(r.get("reach"))), -_num(r.get("engagement"))))
    clean = [r for r in ranked if not is_noise_post(r)]
    top_posts = [
        {
            "id": r.get("id"), "author_handle": r.get("author_handle"), "text": r.get("text"),
            "reach": r.get("reach"), "engagement": r.get("engagement"), "likes": r.get("likes"),
            "published_at": r.get("published_at"),
        }
        for r in (clean or ranked)
    ][:top_n]

    return {
        "total_mentions": len(rows),
        "total_reach": total_reach,
        "total_engagement": total_engagement,
        "total_interactions": total_interactions,
        "sentiment_breakdown": sentiment_breakdown,
        "trend": trend,
        "channel_breakdown": channel_breakdown,
        "top_authors": top_authors,
        "top_posts": top_posts,
    }


def daily_visibility_components(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        day = _day(r)
        if day is None:
            continue
        bucket = acc.setdefault(day, {"date": day, "reach": 0.0, "volume": 0, "audience": 0.0, "amplification": 0.0,
                                      "reach_n": 0})
        bucket["reach"] += _num(r.get("reach"))
        if _num(r.get("reach")) > 0:
            bucket["reach_n"] += 1
        bucket["volume"] += 1
        bucket["audience"] += _num(r.get("author_followers"))
        bucket["amplification"] += _num(r.get("shares"))
    return [acc[day] for day in sorted(acc)]

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.metrics.aggregate import _bucket_sentiment, _num


def week_start(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    monday = d - timedelta(days=d.weekday())
    return monday.isoformat()


def weekly_volume(rows: list[dict]) -> list[dict]:
    acc: dict[str, int] = defaultdict(int)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += 1
    return [{"week_start": w, "volume": v} for w, v in sorted(acc.items())]


def detect_peaks(rows: list[dict], k: float = 2.0, top_n: int = 3) -> list[dict]:
    weeks: dict[str, dict] = {}
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        w = week_start(pub)
        bucket = weeks.setdefault(w, {"volume": 0, "channels": Counter()})
        bucket["volume"] += 1
        ch = r.get("channel")
        if ch:
            bucket["channels"][ch] += 1
    ordered = sorted(weeks.items())
    if len(ordered) < 3:
        return []
    volumes = [b["volume"] for _, b in ordered]
    baseline = statistics.median(volumes)
    if baseline <= 0:
        return []
    candidates = []
    for i, (w, b) in enumerate(ordered):
        vol = b["volume"]
        prev_v = ordered[i - 1][1]["volume"] if i > 0 else 0
        next_v = ordered[i + 1][1]["volume"] if i < len(ordered) - 1 else 0
        if vol >= baseline * k and vol >= prev_v and vol >= next_v:
            candidates.append((w, b, vol))
    candidates.sort(key=lambda c: (-c[2], c[0]))
    top = sorted(candidates[:top_n], key=lambda c: c[0])
    peaks = []
    for idx, (w, b, vol) in enumerate(top):
        end = (date.fromisoformat(w) + timedelta(days=6)).isoformat()
        top_channel = b["channels"].most_common(1)[0][0] if b["channels"] else None
        peaks.append({
            "label": chr(ord("A") + idx),
            "week_start": w,
            "week_end": end,
            "volume": vol,
            "pct_vs_baseline": round((vol - baseline) / baseline * 100),
            "top_channel": top_channel,
        })
    return peaks


def sentiment_over_time(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = defaultdict(lambda: {"positive": 0, "negative": 0, "neutral": 0})
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "unknown":
            continue
        acc[week_start(pub)][bucket] += 1
    return [{"week_start": w, **counts} for w, counts in sorted(acc.items())]


def enriched_top_authors(rows: list[dict], top_n: int = 10) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        handle = r.get("author_handle")
        if handle is None:
            continue
        a = acc.setdefault(handle, {
            "mentions": 0, "pos": 0, "neg": 0, "neu": 0,
            "reach_sum": 0.0, "eng_sum": 0.0, "channels": Counter(),
        })
        a["mentions"] += 1
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            a["pos"] += 1
        elif bucket == "negative":
            a["neg"] += 1
        elif bucket == "neutral":
            a["neu"] += 1
        a["reach_sum"] += _num(r.get("reach"))
        a["eng_sum"] += _num(r.get("engagement"))
        ch = r.get("channel")
        if ch:
            a["channels"][ch] += 1
    out = []
    for handle, a in acc.items():
        m = a["mentions"]
        out.append({
            "author_handle": handle,
            "channel": a["channels"].most_common(1)[0][0] if a["channels"] else None,
            "mentions": m, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"],
            "reach_avg": round(a["reach_sum"] / m) if m else 0,
            "engagement_avg": round(a["eng_sum"] / m, 2) if m else 0.0,
        })
    out.sort(key=lambda x: (-x["neg"], -x["mentions"]))
    return out[:top_n]

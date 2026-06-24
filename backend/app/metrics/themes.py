from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.metrics.aggregate import _bucket_sentiment, _num
from app.metrics.insights import week_start


def _compile_matchers(taxonomy: list[dict]) -> list[tuple[str, re.Pattern]]:
    matchers: list[tuple[str, re.Pattern]] = []
    for t in taxonomy:
        kws = [re.escape(k) for k in t.get("keywords", []) if k]
        if not kws:
            continue
        pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(kws), re.IGNORECASE | re.UNICODE)
        matchers.append((t["id"], pat))
    return matchers


def assign_themes(rows: list[dict], taxonomy: list[dict]) -> tuple[dict[str, list[dict]], int]:
    matchers = _compile_matchers(taxonomy)
    by_theme: dict[str, list[dict]] = {t["id"]: [] for t in taxonomy}
    classified = 0
    for r in rows:
        text = r.get("text") or ""
        matched = [tid for tid, pat in matchers if pat.search(text)]
        if matched:
            classified += 1
            for tid in matched:
                by_theme[tid].append(r)
    return by_theme, classified


def _theme_metrics(theme: dict, theme_rows: list[dict], classified: int) -> dict:
    pos = neg = neu = 0
    sent_sum = 0.0
    sent_cnt = 0
    reach_sum = eng_sum = 0.0
    channels: Counter = Counter()
    weeks: dict[str, int] = defaultdict(int)
    for r in theme_rows:
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            pos += 1
        elif b == "negative":
            neg += 1
        elif b == "neutral":
            neu += 1
        s = r.get("sentiment")
        if s is not None:
            sent_sum += float(s)
            sent_cnt += 1
        reach_sum += _num(r.get("reach"))
        eng_sum += _num(r.get("engagement"))
        ch = r.get("channel")
        if ch:
            channels[ch] += 1
        pub = r.get("published_at")
        if pub:
            weeks[week_start(pub)] += 1
    volume = len(theme_rows)
    return {
        "id": theme["id"], "name": theme["name"], "description": theme.get("description", ""),
        "volume": volume,
        "share": round(volume / classified, 4) if classified else 0.0,
        "sentiment": {"pos": pos, "neu": neu, "neg": neg},
        "sentiment_score": round(sent_sum / sent_cnt, 4) if sent_cnt else None,
        "delta_volume_pct": None,
        "trend": [{"week_start": w, "volume": v} for w, v in sorted(weeks.items())],
        "reach_sum": round(reach_sum),
        "engagement_avg": round(eng_sum / volume, 2) if volume else 0.0,
        "top_channel": channels.most_common(1)[0][0] if channels else None,
    }


def _delta_pct(cur: int, prev: int | None) -> int | None:
    if prev is None or prev <= 0:
        return None
    return round((cur - prev) / prev * 100)


def theme_breakdown(rows: list[dict], prev_rows: list[dict] | None, taxonomy: list[dict], config: dict) -> dict:
    by_theme, classified = assign_themes(rows, taxonomy)
    prev_by_theme = assign_themes(prev_rows, taxonomy)[0] if prev_rows is not None else None
    themes: list[dict] = []
    for t in taxonomy:
        m = _theme_metrics(t, by_theme[t["id"]], classified)
        prev_vol = len(prev_by_theme[t["id"]]) if prev_by_theme is not None else None
        m["delta_volume_pct"] = _delta_pct(m["volume"], prev_vol)
        themes.append(m)
    themes.sort(key=lambda m: -m["volume"])
    return {
        "themes": themes,
        "classified": classified,
        "unclassified": len(rows) - classified,
        "total": len(rows),
    }

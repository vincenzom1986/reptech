from app.metrics.exec_signals import compress_signals, signals_have_data

_SUMMARY = {
    "total_mentions": 200, "total_interactions": 1500,
    "sentiment_breakdown": {"positive": 100, "neutral": 60, "negative": 40, "unknown": 0},
    "channel_breakdown": [
        {"channel": "twitter", "volume": 120, "sentiment": {"pos": 40, "neu": 50, "neg": 30}},
        {"channel": "instagram", "volume": 80, "sentiment": {"pos": 60, "neu": 15, "neg": 5}},
    ],
    "weekly_extremes": {"max": {"week_start": "2026-02-02", "volume": 90, "theme": "Colazione"},
                        "min": {"week_start": "2026-03-09", "volume": 5, "theme": None}},
    "sentiment_extremes": {"positive": {"week_start": "2026-05-11", "count": 30, "theme": "Ricette"},
                           "negative": {"week_start": "2026-02-02", "count": 25, "theme": "Qualità"}},
}
_MOMENTUM = {
    "kpis": [
        {"key": "mentions", "label": "Menzioni", "kind": "count", "current": 200, "previous": 150, "delta": 33.3},
        {"key": "positive_pct", "label": "% Positivi", "kind": "share", "current": 50.0, "previous": 45.0, "delta": 5.0},
    ],
    "movers": {"rising": [{"id": "t1", "name": "Senza Zucchero", "volume": 40, "delta_volume_pct": 56.0, "sentiment_score": 0.4}],
               "falling": [{"id": "t2", "name": "Locale Sano", "volume": 10, "delta_volume_pct": -57.0, "sentiment_score": -0.1}]},
    "needs_generation": False,
}
_INDICES = {
    "visibility": {"value": 74.0, "delta": 2.0, "series": []},
    "reputational_impact": {"value": 59.0, "delta": -3.0, "coverage": 0.62, "series": []},
}
_FILTERS = {"from": "2026-05-01", "to": "2026-05-31", "channel": None, "brand": None,
            "exclude_spam": True, "exclude_duplicates": True}


def test_compress_signals_full():
    s = compress_signals(filters=_FILTERS, summary=_SUMMARY, momentum=_MOMENTUM, indices=_INDICES)
    assert s["totals"] == {"mentions": 200, "interactions": 1500}
    assert s["sentiment_split"] == {"positive_pct": 50.0, "neutral_pct": 30.0, "negative_pct": 20.0}
    assert s["window"]["from"] == "2026-05-01" and s["window"]["exclude_spam"] is True
    assert [k["key"] for k in s["momentum"]["kpis"]] == ["mentions", "positive_pct"]
    assert s["momentum"]["kpis"][0] == {"key": "mentions", "label": "Menzioni", "kind": "count", "current": 200, "delta": 33.3}
    assert s["momentum"]["themes_rising"] == [{"name": "Senza Zucchero", "delta_volume_pct": 56.0, "volume": 40}]
    assert s["momentum"]["themes_falling"] == [{"name": "Locale Sano", "delta_volume_pct": -57.0, "volume": 10}]
    assert s["indices"] == {"visibility": {"value": 74.0, "delta": 2.0},
                            "reputational": {"value": 59.0, "delta": -3.0, "coverage": 0.62}}
    assert s["peaks"]["volume"] == {"week_start": "2026-02-02", "theme": "Colazione"}
    assert s["peaks"]["sentiment_positive"] == {"week_start": "2026-05-11", "theme": "Ricette"}
    assert s["peaks"]["sentiment_negative"] == {"week_start": "2026-02-02", "theme": "Qualità"}
    assert s["top_channels"][0] == {"channel": "twitter", "volume": 120, "sentiment": {"pos": 40, "neu": 50, "neg": 30}}
    assert len(s["top_channels"]) == 2


def test_compress_signals_needs_generation_and_empty_extremes():
    mom = {"kpis": _MOMENTUM["kpis"], "movers": {"rising": [], "falling": []}, "needs_generation": True}
    summ = {**_SUMMARY, "weekly_extremes": None, "sentiment_extremes": None}
    s = compress_signals(filters=_FILTERS, summary=summ, momentum=mom, indices=_INDICES)
    assert s["momentum"]["themes_rising"] == [] and s["momentum"]["themes_falling"] == []
    assert s["peaks"] == {"volume": None, "sentiment_positive": None, "sentiment_negative": None}


def test_signals_have_data():
    full = compress_signals(filters=_FILTERS, summary=_SUMMARY, momentum=_MOMENTUM, indices=_INDICES)
    assert signals_have_data(full) is True
    empty_summary = {"total_mentions": 0, "total_interactions": 0, "sentiment_breakdown": {},
                     "channel_breakdown": [], "weekly_extremes": None, "sentiment_extremes": None}
    empty_mom = {"kpis": [], "movers": {"rising": [], "falling": []}, "needs_generation": False}
    empty = compress_signals(filters=_FILTERS, summary=empty_summary, momentum=empty_mom, indices=_INDICES)
    assert signals_have_data(empty) is False

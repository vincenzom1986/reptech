from app.metrics.aggregate import daily_visibility_components, summarize

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love", "channel": "instagram", "sentiment": 1.0,
     "reach": 100, "engagement": 5.0, "likes": 5, "shares": 2, "author_followers": 10,
     "published_at": "2026-05-01T00:00:00"},
    {"id": 2, "author_handle": "@ann", "text": "hate", "channel": "x", "sentiment": -1.0,
     "reach": 50, "engagement": 2.0, "likes": 0, "shares": 0, "author_followers": 0,
     "published_at": "2026-05-02T00:00:00"},
    {"id": 3, "author_handle": "@joe", "text": "meh", "channel": "instagram", "sentiment": 0.0,
     "reach": 10, "engagement": 1.0, "likes": 1, "shares": 1, "author_followers": 10,
     "published_at": "2026-05-01T00:00:00"},
]


def test_summarize_totals_and_sentiment():
    s = summarize(ROWS)
    assert s["total_mentions"] == 3
    assert s["total_reach"] == 160
    assert s["total_engagement"] == 8.0
    assert s["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}


def test_summarize_trend_and_channels():
    s = summarize(ROWS)
    assert s["trend"] == [
        {"date": "2026-05-01", "volume": 2, "avg_sentiment": 0.5},
        {"date": "2026-05-02", "volume": 1, "avg_sentiment": -1.0},
    ]
    assert s["channel_breakdown"] == [
        {"channel": "instagram", "volume": 2, "sentiment": {"pos": 1, "neu": 1, "neg": 0}},
        {"channel": "x", "volume": 1, "sentiment": {"pos": 0, "neu": 0, "neg": 1}},
    ]


def test_summarize_top_authors_and_posts():
    s = summarize(ROWS)
    assert s["top_authors"][0] == {"author_handle": "@joe", "volume": 2, "reach": 110}
    assert [p["id"] for p in s["top_posts"]] == [1, 2, 3]


def test_daily_visibility_components():
    comps = daily_visibility_components(ROWS)
    assert comps == [
        {"date": "2026-05-01", "reach": 110.0, "volume": 2, "audience": 20.0, "amplification": 3.0, "reach_n": 2},
        {"date": "2026-05-02", "reach": 50.0, "volume": 1, "audience": 0.0, "amplification": 0.0, "reach_n": 1},
    ]

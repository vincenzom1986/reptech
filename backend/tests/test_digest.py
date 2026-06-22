from app.ai.digest import build_digest, select_text_sample
from app.metrics.indices import DEFAULT_INDEX_CONFIG

ROWS = [
    {"id": 1, "author_handle": "@joe", "text": "love it", "channel": "x", "sentiment": 1.0,
     "reach": 100, "shares": 2, "author_followers": 10, "published_at": "2026-05-01T00:00:00"},
    {"id": 2, "author_handle": "@ann", "text": "hate it", "channel": "web", "sentiment": -1.0,
     "reach": 50, "shares": 0, "author_followers": 0, "published_at": "2026-05-02T00:00:00"},
    {"id": 3, "author_handle": "@bob", "text": "meh", "channel": "x", "sentiment": 0.0,
     "reach": 10, "shares": 1, "author_followers": 5, "published_at": "2026-05-01T00:00:00"},
]


def test_select_text_sample_picks_top_and_truncates():
    rows = [{"id": 1, "text": "x" * 500, "sentiment": 1.0, "reach": 999}]
    sample = select_text_sample(rows)
    assert sample[0]["id"] == 1
    assert len(sample[0]["text"]) == 280


def test_build_digest_has_metrics_and_sample():
    d = build_digest(ROWS, DEFAULT_INDEX_CONFIG)
    assert d["totals"]["mentions"] == 3
    assert d["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert "visibility_index" in d
    assert d["reputational_index"]["coverage"] == 1.0
    assert len(d["text_sample"]) >= 1
    assert {"author_handle", "text", "reach", "sentiment"} <= set(d["top_posts"][0])

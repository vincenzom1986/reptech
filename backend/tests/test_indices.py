from app.metrics.indices import (
    DEFAULT_INDEX_CONFIG,
    authority,
    normalize_series,
    reputational_impact_index,
    visibility_index,
)


def test_normalize_series_minmax_log():
    assert normalize_series([0.0, 10.0]) == [0.0, 1.0]


def test_normalize_series_constant_and_zero():
    assert normalize_series([5.0, 5.0]) == [1.0, 1.0]
    assert normalize_series([0.0, 0.0]) == [0.0, 0.0]
    assert normalize_series([7.0]) == [1.0]


def test_authority_bounds_and_disabled():
    from math import log1p
    assert authority(0, 2.0, True) == 0.5
    f = 1000.0
    assert authority(f, log1p(f), True) == 1.5
    assert authority(50, 4.0, False) == 1.0
    assert authority(50, 0.0, True) == 1.0  # no follower data anywhere


def test_visibility_index_two_days():
    comps = [
        {"date": "2026-05-01", "reach": 0, "volume": 0, "audience": 0, "amplification": 0},
        {"date": "2026-05-02", "reach": 10, "volume": 10, "audience": 10, "amplification": 10},
    ]
    out = visibility_index(comps, DEFAULT_INDEX_CONFIG["visibility_weights"])
    assert out["value"] == 50.0
    assert out["series"] == [
        {"date": "2026-05-01", "value": 0.0},
        {"date": "2026-05-02", "value": 100.0},
    ]


def test_reputational_balanced_is_zero():
    mentions = [
        {"sentiment": 1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
        {"sentiment": -1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
    ]
    out = reputational_impact_index(mentions, DEFAULT_INDEX_CONFIG)
    assert out["value"] == 0.0
    assert out["coverage"] == 1.0
    assert any("authority" in f for f in out["fallbacks"])


def test_reputational_coverage_and_engagement_fallback():
    mentions = [
        {"sentiment": 1.0, "reach": None, "engagement": 5.0, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
        {"sentiment": None, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
    ]
    out = reputational_impact_index(mentions, DEFAULT_INDEX_CONFIG)
    assert out["value"] == 100.0
    assert out["coverage"] == 0.5
    assert any("engagement" in f for f in out["fallbacks"])


def test_reputational_no_sentiment():
    out = reputational_impact_index([{"sentiment": None, "reach": 1}], DEFAULT_INDEX_CONFIG)
    assert out["value"] == 0.0
    assert out["coverage"] == 0.0


def test_reputational_skips_null_date_from_series():
    mentions = [
        {"sentiment": 1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": "2026-05-01T00:00:00"},
        {"sentiment": -1.0, "reach": 10, "engagement": None, "author_followers": None, "published_at": None},
    ]
    out = reputational_impact_index(mentions, DEFAULT_INDEX_CONFIG)
    # the null-date mention still affects the scalar value (balanced -> 0.0) ...
    assert out["value"] == 0.0
    # ... but the series contains only the dated mention, no '—' bucket
    assert [p["date"] for p in out["series"]] == ["2026-05-01"]

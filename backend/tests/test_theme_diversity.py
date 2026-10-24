from app.metrics.themes import _theme_metrics

THEME = {"id": "t", "name": "T", "description": "", "keywords": ["x"]}

def test_low_diversity_flagged():
    rows = [{"text": "stessa frase promo", "author_handle": "brand", "reach": 1, "sentiment": 1.0}] * 30
    m = _theme_metrics(THEME, rows, classified=30)
    assert m["low_diversity"] is True
    assert m["diversity_reason"]

def test_high_diversity_not_flagged():
    rows = [{"text": f"discussione varia numero {i}", "author_handle": f"u{i}", "reach": 1, "sentiment": 0.0} for i in range(30)]
    m = _theme_metrics(THEME, rows, classified=30)
    assert m["low_diversity"] is False

def test_small_theme_exempt():
    rows = [{"text": "uguale", "author_handle": "a", "reach": 1, "sentiment": 1.0}] * 10  # volume<20
    m = _theme_metrics(THEME, rows, classified=10)
    assert m["low_diversity"] is False


def test_few_authors_threshold_tolerates_news_outlets():
    # News datasets have few authors by nature (outlets): 10 authors over 100 rows (0.10) is normal.
    rows = [{"text": f"articolo diverso numero {i}", "author_handle": f"testata{i % 10}", "reach": 1, "sentiment": 0.0}
            for i in range(100)]
    assert _theme_metrics(THEME, rows, classified=100)["low_diversity"] is False


def test_few_authors_still_flagged_when_extreme():
    # 5 authors over 100 rows (0.05): a promo network pushing the same topic.
    rows = [{"text": f"casino bonus offerta {i}", "author_handle": f"affiliato{i % 5}", "reach": 1, "sentiment": 0.5}
            for i in range(100)]
    m = _theme_metrics(THEME, rows, classified=100)
    assert m["low_diversity"] is True
    assert m["diversity_reason"] == "pochi autori"

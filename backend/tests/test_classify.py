from app.ingest.classify import classify


def test_classify_mention_when_content_columns_present():
    g, _ = classify(["Author", "Message", "Date", "Likes"], [])
    assert g == "mention"


def test_classify_aggregate_when_only_metrics_and_date():
    g, _ = classify(["Date", "Volume", "Reach", "Share of Voice"], [])
    assert g == "aggregate"


def test_classify_defaults_to_mention_when_unclear():
    g, _ = classify(["Foo", "Bar"], [])
    assert g == "mention"

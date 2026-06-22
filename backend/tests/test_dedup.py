from app.ingest.dedup import dedup, dedup_key


def test_dedup_key_prefers_external_id():
    assert dedup_key({"external_id": "123", "url": "u"}) == "ext:123"
    assert dedup_key({"url": "http://x"}) == "url:http://x"
    assert dedup_key({"text": "no keys"}) is None


def test_dedup_removes_within_batch_and_against_existing():
    records = [
        {"external_id": "1", "text": "a"},
        {"external_id": "1", "text": "dup in batch"},
        {"url": "http://y", "text": "b"},
        {"text": "no key kept"},
    ]
    kept, skipped = dedup(records, existing_keys={"url:http://y"})
    assert skipped == 2  # batch dup + existing url
    texts = [r["text"] for r in kept]
    assert texts == ["a", "no key kept"]

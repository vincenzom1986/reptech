import pytest
from app.ingest.sources.brandwatch import BrandwatchClient, normalize_bw_mention


def test_normalize_full():
    raw = {
        "snippet": "Hello world", "date": "2026-01-15T10:00:00.000+0000",
        "pageTypeName": "Twitter", "author": "user123", "fullname": "User Name",
        "twitterFollowers": 5000, "sentiment": "positive", "domain": "twitter.com",
        "country": "IT", "gender": "male", "impressions": 12000,
        "url": "https://twitter.com/user123/1", "language": "it",
        "resourceId": "bw-res-42",
    }
    result = normalize_bw_mention(raw)
    assert result["text"] == "Hello world"
    assert result["channel"] == "Twitter"
    assert result["author_handle"] == "user123"
    assert result["sentiment"] == pytest.approx(0.5)
    assert result["reach"] == 12000
    assert result["raw"]["resourceId"] == "bw-res-42"


def test_normalize_sentiment_mapping():
    assert normalize_bw_mention({"sentiment": "negative"})["sentiment"] == pytest.approx(-0.5)
    assert normalize_bw_mention({"sentiment": "neutral"})["sentiment"] == pytest.approx(0.0)
    assert normalize_bw_mention({})["sentiment"] is None


def test_normalize_text_fallback():
    # snippet vuoto → fallback su title
    r = normalize_bw_mention({"snippet": "", "title": "Fallback title"})
    assert r["text"] == "Fallback title"


def test_fetch_mentions_pagination(httpx_mock):
    # Simula 2 pagine: prima con nextCursor, seconda senza
    httpx_mock.add_response(json={
        "results": [{"resourceId": "1", "snippet": "A"}],
        "nextCursor": "abc",
    })
    httpx_mock.add_response(json={
        "results": [{"resourceId": "2", "snippet": "B"}],
    })
    client = BrandwatchClient("fake-token")
    from datetime import date
    mentions = list(client.fetch_mentions(123, 456, date(2026, 1, 1), date(2026, 1, 31)))
    assert len(mentions) == 2
    assert mentions[0]["resourceId"] == "1"

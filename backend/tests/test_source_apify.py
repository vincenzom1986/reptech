"""Connettore Apify: lancia un attore social, ne legge il dataset e lo porta nello schema canonico con
lo STESSO percorso dell'import JSON (appiattimento → mapping euristico → normalizzazione), più le
correzioni di mapping del preset. Nessuna chiamata reale: httpx.MockTransport.

Le fixture hanno la FORMA dei dataset reali (campi e formati presi da un giro vero del 2026-12-11,
3 elementi per attore) ma contenuti inventati."""
import json

import httpx
import pytest

from app.config import settings
from app.ingest.sources import get_source, runner
from app.ingest.sources.base import ConfigError, FetchError
from app.models import DataSource, Dataset, Mention
from tests.test_json_mapping import LINKEDIN, TIKTOK

TOKEN = "apify_api_test"

INSTAGRAM = [{"id": "3790", "type": "Image", "shortCode": "DX1", "caption": "Nuove filiali #bancaaurora",
              "url": "https://www.instagram.com/p/DX1/", "commentsCount": 4, "likesCount": 222,
              "timestamp": "2026-12-10T20:34:24.000Z", "ownerUsername": "giornale.it",
              "ownerFullName": "Giornale", "videoPlayCount": None}]
FACEBOOK = [{"postId": "1259", "url": "https://www.facebook.com/bancaaurora/posts/1259", "text": "Siamo alle finali",
             "time": "2026-11-17T12:25:02.000Z", "timestamp": 1794918302,
             "user": {"id": "1000", "name": "Banca Aurora"}, "likes": 120, "comments": 8, "shares": 3,
             "viewsCount": 2401, "pageName": "bancaaurora"}]
X = [{"type": "tweet", "id": "2131", "url": "https://x.com/utente/status/2131",
      "twitterUrl": "https://twitter.com/utente/status/2131", "text": "Un miliardo per la sicurezza",
      "source": "", "retweetCount": 1, "replyCount": 2, "likeCount": 7, "viewCount": 40,
      "createdAt": "Fri Dec 11 11:00:22 +0000 2026", "lang": "it", "conversationId": "2131",
      "inReplyToId": None, "author": {"userName": "utente", "name": "Utente", "followers": 300}}]
REDDIT = [{"id": "t3_1yc", "parsedId": "1yc", "dataType": "post", "title": "Bonus Banca Aurora",
           "body": "Qualcuno ha ricevuto il bonus?", "url": "https://www.reddit.com/r/italy/comments/1yc/",
           "link": "https://www.reddit.com/r/italy/comments/1yc/", "username": "redditor1",
           "createdAt": "2026-12-04T11:43:28.576Z", "upVotes": 2, "numberOfComments": 5, "contentType": "text"},
          {"id": "t3_1yd", "dataType": "post", "title": "Solo titolo", "body": "",
           "url": "https://www.reddit.com/r/italy/comments/1yd/", "username": "redditor2",
           "createdAt": "2026-12-05T08:00:00.000Z", "upVotes": 0, "numberOfComments": 0}]


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr(settings, "apify_api_token", TOKEN)


def _apify(items, *, status="SUCCEEDED", seen=None):
    """Finta API Apify: avvio dell'attore → stato del run → elementi del dataset."""
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        path = request.url.path
        if request.method == "POST" and path.endswith("/runs"):
            return httpx.Response(201, json={"data": {"id": "run1", "status": "RUNNING", "defaultDatasetId": "ds1"}})
        if path == "/v2/actor-runs/run1":
            return httpx.Response(200, json={"data": {"id": "run1", "status": status, "defaultDatasetId": "ds1"}})
        if path == "/v2/datasets/ds1/items":
            return httpx.Response(200, json=items)
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(handler))


def _fetch(cfg, items, seen=None):
    return get_source("apify").fetch(cfg, http=_apify(items, seen=seen))


def test_validate_presets_and_limits(token):
    src = get_source("apify")
    cfg = src.validate({"preset": "tiktok", "query": "  banca   aurora "})
    assert cfg == {"preset": "tiktok", "actor": "clockworks~tiktok-scraper", "query": "banca aurora", "max_items": 20}
    assert src.validate({"preset": "linkedin", "query": "credinord", "max_items": 5000})["max_items"] == 100
    with pytest.raises(ConfigError):
        src.validate({"preset": "tiktok", "query": "ab"})
    with pytest.raises(ConfigError):
        src.validate({"preset": "myspace", "query": "banca"})
    with pytest.raises(ConfigError, match="facebook"):
        src.validate({"preset": "facebook", "query": "banca aurora"})          # servono URL di pagine
    fb = src.validate({"preset": "facebook", "query": "https://www.facebook.com/a/, https://facebook.com/b"})
    assert fb["query"] == "https://www.facebook.com/a/ https://facebook.com/b"
    generic = src.validate({"preset": "custom", "actor": "user/attore", "input": {"x": 1}})
    assert (generic["actor"], generic["input"]) == ("user~attore", {"x": 1})
    with pytest.raises(ConfigError):
        src.validate({"preset": "custom", "actor": "user/attore", "input": "non json"})


def test_validate_requires_token(monkeypatch):
    monkeypatch.setattr(settings, "apify_api_token", None)
    with pytest.raises(ConfigError, match="APIFY_API_TOKEN"):
        get_source("apify").validate({"preset": "tiktok", "query": "banca aurora"})


def test_run_options_cap_items_and_cost(token):
    seen = []
    _fetch({"preset": "tiktok", "query": "banca aurora", "max_items": 2}, TIKTOK, seen)
    start = seen[0]
    assert start.url.path == "/v2/acts/clockworks~tiktok-scraper/runs"
    assert start.headers["Authorization"] == f"Bearer {TOKEN}"
    assert (start.url.params["maxItems"], start.url.params["maxTotalChargeUsd"]) == ("2", "0.5")
    assert json.loads(start.content) == {"searchQueries": ["banca aurora"], "resultsPerPage": 2}
    assert seen[-1].url.params["limit"] == "2"


@pytest.mark.parametrize("preset,query,items,expected_input,expected", [
    ("tiktok", "banca aurora", TIKTOK, {"searchQueries": ["banca aurora"], "resultsPerPage": 20},
     {"text": "post uno", "author_handle": "user1", "channel": "TikTok", "likes": 5}),
    ("linkedin", "credinord", LINKEDIN, {"searchQueries": ["credinord"], "maxPosts": 20},
     {"text": "post aziendale", "channel": "LinkedIn", "likes": 29}),
    ("instagram", "#bancaaurora", INSTAGRAM, {"hashtags": ["bancaaurora"], "resultsLimit": 20},
     {"text": "Nuove filiali #bancaaurora", "author_handle": "giornale.it", "author_name": "Giornale",
      "likes": 222, "comments": 4, "channel": "Instagram", "external_id": "3790"}),
    ("facebook", "https://www.facebook.com/bancaaurora/", FACEBOOK,
     {"startUrls": [{"url": "https://www.facebook.com/bancaaurora/"}], "resultsLimit": 20},
     {"text": "Siamo alle finali", "author_handle": "Banca Aurora", "likes": 120, "views": 2401,
      "channel": "Facebook", "external_id": "1259"}),
    ("x", "banca aurora", X, {"searchTerms": ["banca aurora"], "maxItems": 20, "sort": "Latest", "tweetLanguage": "it"},
     {"text": "Un miliardo per la sicurezza", "author_handle": "utente", "likes": 7, "views": 40, "shares": 1,
      "comments": 2, "author_followers": 300, "channel": "Twitter", "thread_id": "2131"}),
    ("reddit", "banca aurora", REDDIT,
     {"searches": ["banca aurora"], "maxItems": 20, "skipComments": True, "sort": "new"},
     {"text": "Qualcuno ha ricevuto il bonus?", "title": "Bonus Banca Aurora", "author_handle": "redditor1",
      "likes": 2, "comments": 5, "channel": "Reddit"}),
])
def test_presets_map_real_shapes(token, preset, query, items, expected_input, expected):
    seen = []
    records = _fetch({"preset": preset, "query": query}, items, seen)
    assert json.loads(seen[0].content) == expected_input
    r = records[0]
    assert {k: r.get(k) for k in expected} == expected
    assert r["source_tool"] == "apify" and r["published_at"].year == 2026
    assert isinstance(r["raw"], dict) and "raw" not in r["raw"]        # riga originale conservata


def test_instagram_keywords_use_keyword_search(token):
    seen = []
    _fetch({"preset": "instagram", "query": "banca aurora"}, INSTAGRAM, seen)
    assert json.loads(seen[0].content) == {"hashtags": ["banca aurora"], "resultsLimit": 20, "keywordSearch": True}


def test_reddit_post_without_body_uses_title(token):
    records = _fetch({"preset": "reddit", "query": "banca aurora"}, REDDIT)
    assert records[1]["text"] == "Solo titolo"


def test_linkedin_merges_posts_and_comments(token):
    records = _fetch({"preset": "linkedin", "query": "credinord"}, LINKEDIN)
    assert [r["text"] for r in records] == ["post aziendale", "bel post!", "altro post", "non sono d'accordo"]


def test_custom_actor_passes_input_through(token):
    seen = []
    records = _fetch({"preset": "custom", "actor": "user~attore", "input": {"q": 1}, "max_items": 5}, TIKTOK, seen)
    assert seen[0].url.path == "/v2/acts/user~attore/runs" and json.loads(seen[0].content) == {"q": 1}
    assert records[0]["channel"] == "TikTok"                      # canale dedotto dall'URL


def test_fetch_failed_run_is_readable_error(token):
    with pytest.raises(FetchError, match="FAILED"):
        get_source("apify").fetch({"preset": "tiktok", "query": "banca aurora"}, http=_apify([], status="FAILED"))


def test_fetch_empty_dataset(token):
    assert _fetch({"preset": "tiktok", "query": "banca aurora"}, []) == []


def test_run_source_keeps_original_row_as_raw(db, db_org_id, token, monkeypatch):
    from tests.reptech_helpers import make_project
    monkeypatch.setattr(runner, "HTTP_FACTORY", lambda: _apify(TIKTOK))
    pid, _ = make_project(db, db_org_id, kind="listening")
    s = DataSource(project_id=pid, kind="apify", name="TikTok banca",
                   config={"preset": "tiktok", "query": "banca aurora"}, interval_minutes=60, enabled=True)
    db.add(s)
    db.commit()
    res = runner.run_source(db, s)
    assert (res["status"], res["new"]) == ("ok", 2)
    assert db.get(Dataset, res["dataset_id"]).source_tool == "apify"
    m = db.query(Mention).filter_by(author_handle="user2").one()
    assert (m.channel, m.text, m.source_tool) == ("TikTok", "post due", "apify")
    assert m.raw["webVideoUrl"] == "https://www.tiktok.com/@user2/video/2" and "raw" not in m.raw
    assert runner.run_source(db, s)["new"] == 0                # stessi video: deduplicati per URL


def test_kinds_lists_apify(client, db_org_id):
    pid = client.post("/projects", json={"name": "p"}).json()["id"]
    kinds = {k["kind"] for k in client.get(f"/projects/{pid}/sources/kinds").json()}
    assert {"rss", "gdelt", "apify"} <= kinds

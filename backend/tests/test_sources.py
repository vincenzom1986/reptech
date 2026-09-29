import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.ingest.sources import get_source
from app.ingest.sources import runner
from app.ingest.sources.base import ConfigError, FetchError, check_public_url
from app.ingest.sources.rss import clean_html, parse_date, parse_feed
from app.models import DataSource, Dataset, Mention

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Il Quotidiano</title>
<item><title>Banca XYZ multata</title><link>https://q.it/a1</link><guid>q-1</guid>
<description>&lt;p&gt;La &lt;b&gt;Banca XYZ&lt;/b&gt; &amp;egrave; stata multata&lt;/p&gt;</description>
<pubDate>Wed, 24 Sep 2026 10:00:00 +0200</pubDate></item>
<item><title>Solo titolo</title><link>https://q.it/a2</link></item>
<item><title></title><description></description></item>
</channel></rss>"""
ATOM = b"""<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title>
<entry><title>Voce</title><link rel="alternate" href="https://b.it/1"/><id>tag:b,1</id>
<updated>2026-09-24T08:00:00Z</updated><summary>Testo della voce</summary><author><name>Ada</name></author></entry></feed>"""


def test_parse_rss_and_atom():
    title, items = parse_feed(RSS)
    assert title == "Il Quotidiano" and len(items) == 3 and items[0]["id"] == "q-1"
    assert clean_html(items[0]["body"]) == "La Banca XYZ è stata multata"
    assert parse_date(items[0]["date"]) == datetime(2026, 9, 24, 8, tzinfo=timezone.utc)
    t, a = parse_feed(ATOM)
    assert t == "Blog" and a[0]["link"] == "https://b.it/1" and a[0]["author"] == "Ada"
    assert parse_date(a[0]["date"]) == datetime(2026, 9, 24, 8, tzinfo=timezone.utc)
    assert parse_date("boh") is None
    with pytest.raises(FetchError):
        parse_feed(b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a 'aaaa'>]><rss><channel/></rss>")
    with pytest.raises(FetchError):
        parse_feed(b"non xml")
    with pytest.raises(FetchError):
        parse_feed(b"<html><body/></html>")


def test_public_url_guard(monkeypatch):
    assert check_public_url("https://93.184.216.34/feed") == "https://93.184.216.34/feed"
    for bad in ("ftp://x.it/f", "http://127.0.0.1/f", "http://10.0.0.5/f", "http://169.254.169.254/latest", "nope"):
        with pytest.raises(ConfigError):
            check_public_url(bad)
    monkeypatch.setattr(settings, "sources_allow_private_hosts", True)
    assert check_public_url("http://127.0.0.1:8080/f").startswith("http://127.0.0.1")


def _client(handler):
    return lambda: httpx.Client(transport=httpx.MockTransport(handler))


def test_rss_fetch_records(monkeypatch):
    monkeypatch.setattr(settings, "sources_allow_private_hosts", True)
    recs = get_source("rss").fetch({"url": "http://feed.local/rss"}, http=_client(lambda r: httpx.Response(200, content=RSS))())
    assert [r["external_id"] for r in recs] == ["q-1", "https://q.it/a2"]           # voce vuota scartata
    assert recs[0]["text"] == "La Banca XYZ è stata multata" and recs[0]["title"] == "Banca XYZ multata"
    assert (recs[0]["author_handle"], recs[0]["channel"], recs[0]["source_tool"]) == ("Il Quotidiano", "News", "rss")
    assert recs[1]["text"] == "Solo titolo"
    with pytest.raises(FetchError):
        get_source("rss").fetch({"url": "http://feed.local/rss"}, http=_client(lambda r: httpx.Response(503))())


def test_gdelt_fetch_and_validate():
    seen = {}

    def handler(req):
        seen.update(dict(req.url.params))
        return httpx.Response(200, json={"articles": [
            {"url": "https://g.it/1", "title": "Banca  XYZ, sanzione", "seendate": "20260924T101500Z", "domain": "g.it"},
            {"url": "", "title": "senza link"}]})
    recs = get_source("gdelt").fetch({"query": "\"banca xyz\""}, http=_client(handler)())
    assert seen["query"] == '"banca xyz" sourcelang:italian' and seen["mode"] == "ArtList" and seen["maxrecords"] == "100"
    assert recs == [{"text": "Banca XYZ, sanzione", "title": "Banca XYZ, sanzione", "url": "https://g.it/1",
                     "external_id": "https://g.it/1", "published_at": datetime(2026, 9, 24, 10, 15, tzinfo=timezone.utc),
                     "author_handle": "g.it", "channel": "News", "language": "it", "source_tool": "gdelt"}]
    assert get_source("gdelt").fetch({"query": "abc"}, http=_client(lambda r: httpx.Response(200, content=b""))()) == []
    for bad in ({"query": "x"}, {"query": "abc", "language": "xx"}, {"query": "abc", "timespan": "1y"}):
        with pytest.raises(ConfigError):
            get_source("gdelt").validate(bad)
    with pytest.raises(ConfigError):
        get_source("ftp")


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setattr(settings, "sources_allow_private_hosts", True)
    monkeypatch.setattr(runner, "HTTP_FACTORY", _client(lambda r: httpx.Response(200, content=RSS)))


def _source(db, pid, **kw):
    s = DataSource(project_id=pid, kind="rss", name="Quotidiano", config={"url": "http://feed.local/rss"}, **kw)
    db.add(s)
    db.commit()
    return s


def test_run_source_inserts_and_dedups(db, db_org_id, feed):
    from tests.reptech_helpers import make_project
    pid, _ = make_project(db, db_org_id, kind="listening")
    s = _source(db, pid)
    res = runner.run_source(db, s)
    assert (res["status"], res["fetched"], res["new"]) == ("ok", 2, 2)
    ds = db.get(Dataset, res["dataset_id"])
    assert (ds.source_tool, ds.rows_ok, ds.filename) == ("rss", 2, "rss: Quotidiano")
    m = db.query(Mention).filter_by(external_id="q-1").one()
    assert (m.channel, m.author_handle, m.title, m.source_tool) == ("News", "Il Quotidiano", "Banca XYZ multata", "rss")
    assert m.raw["published_at"].startswith("2026-09-24")
    again = runner.run_source(db, s)
    assert (again["fetched"], again["new"], again["dataset_id"]) == (2, 0, None)       # già presenti
    assert (s.last_status, s.last_new, s.total_new) == ("ok", 0, 2)


def test_run_source_error_recorded(db, db_org_id, monkeypatch):
    from tests.reptech_helpers import make_project
    monkeypatch.setattr(settings, "sources_allow_private_hosts", True)
    monkeypatch.setattr(runner, "HTTP_FACTORY", _client(lambda r: httpx.Response(404)))
    pid, _ = make_project(db, db_org_id, kind="listening")
    s = _source(db, pid)
    res = runner.run_source(db, s)
    assert res["status"] == "error" and "404" in res["error"] and s.last_status == "error"
    assert db.query(Mention).count() == 0


def test_reptech_project_triggers_enrichment(db, db_org_id, feed, monkeypatch):
    from app.api import reptech_jobs
    from tests.reptech_helpers import make_project
    calls = []
    monkeypatch.setattr(reptech_jobs, "_spawn", lambda target: calls.append(target))
    pid, _ = make_project(db, db_org_id)
    runner.run_source(db, _source(db, pid))
    assert len(calls) == 1 and reptech_jobs._JOBS[pid]["status"] == "running"


def test_due_sources_and_run_due(db, db_org_id, db_engine, feed):
    from tests.reptech_helpers import make_project
    pid, _ = make_project(db, db_org_id, kind="listening")
    now = datetime.now(timezone.utc)
    fresh = _source(db, pid, interval_minutes=60, last_run_at=now - timedelta(minutes=10))
    old = _source(db, pid, interval_minutes=60, last_run_at=now - timedelta(minutes=61))
    never = _source(db, pid)
    off = _source(db, pid, enabled=False)
    assert [s.id for s in runner.due_sources(db, now)] == [old.id, never.id]
    assert fresh.id and off.id
    assert runner.run_due(sessionmaker(bind=db_engine), now) == 2
    db.expire_all()
    assert db.query(Mention).count() == 2                  # la seconda fonte deduplica sulla prima


def test_sources_api(client, db_org_id, feed):
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    P = f"/projects/{pid}/sources"
    assert {k["kind"] for k in client.get(P + "/kinds").json()} >= {"rss", "gdelt"}
    assert client.post(P, json={"kind": "rss", "name": "x", "config": {}}).status_code == 422
    assert client.post(P, json={"kind": "boh", "name": "x", "config": {}}).status_code == 422
    assert client.post(P, json={"kind": "rss", "name": "x", "config": {"url": "http://feed.local/rss"},
                                "interval_minutes": 5}).status_code == 422
    s = client.post(P, json={"kind": "rss", "name": "Quotidiano", "config": {"url": "http://feed.local/rss"}}).json()
    assert s["config"]["channel"] == "News" and s["enabled"] is True
    run = client.post(f"{P}/{s['id']}/run").json()
    assert run["new"] == 2 and run["source"]["total_new"] == 2
    assert client.patch(f"{P}/{s['id']}", json={"enabled": False, "interval_minutes": 120}).json()["enabled"] is False
    assert [x["id"] for x in client.get(P).json()] == [s["id"]]
    assert client.delete(f"{P}/{s['id']}").status_code == 204
    assert client.get(P).json() == []
    other = client.post("/projects", json={"name": "Q"}).json()["id"]
    assert client.post(f"/projects/{other}/sources/{s['id']}/run").status_code == 404


def test_sources_api_admin_only(client, db_org_id):
    from app.api.deps import AuthCtx, get_current_user
    from app.main import app
    from app.models import User
    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    member = User(id=2, org_id=db_org_id, email="m@t.io", password_hash="x", name="M", role="member", email_verified=True)
    app.dependency_overrides[get_current_user] = lambda: AuthCtx(user=member, org_id=db_org_id, role="member")
    assert client.get(f"/projects/{pid}/sources").status_code == 403


def test_delete_project_removes_sources(db, db_org_id, feed):
    from app.api.projects import delete_project_cascade
    from tests.reptech_helpers import make_project
    pid, _ = make_project(db, db_org_id, kind="listening")
    runner.run_source(db, _source(db, pid))
    delete_project_cascade(db, pid)
    assert db.query(DataSource).count() == 0 and db.query(Mention).count() == 0

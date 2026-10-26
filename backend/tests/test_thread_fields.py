"""Post vs reply and thread fields (Brandwatch threadEntryType/threadId/threadURL/threadAuthor):
connector, file import, backfill, lens rows/owners/parents and own_accounts config."""
import copy
import io
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.ingest.classify_post_type import classify_post_type
from app.ingest.mapping import _heuristic_match
from app.ingest.sources.brandwatch import normalize_bw_mention
from app.ingest.threads import clean_thread_id, norm_account, thread_fields_from_raw
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.migrations_support import backfill_thread_fields_from_raw
from app.models import Dataset, IndexConfig, Mention, Project

POST_URL = "https://www.instagram.com/p/ABC/"


def _bw_raw(**kw):
    base = {"resourceId": 1, "snippet": "ciao", "date": "2026-10-01T10:00:00Z", "pageTypeName": "Instagram",
            "author": "mario"}
    base.update(kw)
    return base


# --- pure ---------------------------------------------------------------------------------------

def test_thread_fields_from_raw_reply_post_and_blanks():
    reply = thread_fields_from_raw({"threadEntryType": "reply", "threadId": "123", "threadURL": POST_URL,
                                    "threadAuthor": " Veralab "})
    assert reply == {"post_type": "reply", "thread_id": "123", "thread_url": POST_URL, "thread_author": "Veralab"}
    post = thread_fields_from_raw({"threadEntryType": "post", "threadId": "0", "threadURL": POST_URL,
                                   "threadAuthor": "veralab"})
    assert post["post_type"] == "post" and post["thread_id"] is None and post["thread_url"] == POST_URL
    comment = thread_fields_from_raw({"threadEntryType": "comment", "threadId": "0", "threadURL": "javascript:x",
                                      "threadAuthor": "  "})
    assert comment == {"post_type": "reply", "thread_id": None, "thread_url": None, "thread_author": None}
    # file headers are the same keys
    assert thread_fields_from_raw({"Thread Entry Type": "Reply", "Thread Id": 77})["thread_id"] == "77"
    assert thread_fields_from_raw({"snippet": "x"}) == {
        "post_type": None, "thread_id": None, "thread_url": None, "thread_author": None}
    assert thread_fields_from_raw(None)["post_type"] is None and thread_fields_from_raw("x")["post_type"] is None


def test_norm_account_and_thread_id():
    assert norm_account(" @VeraLab ") == "veralab" and norm_account("L'Estetista  Cinica") == "l'estetista cinica"
    assert norm_account(None) == "" and clean_thread_id("0") is None and clean_thread_id(" 5 ") == "5"


def test_normalize_bw_mention_maps_thread_fields():
    rec = normalize_bw_mention(_bw_raw(threadEntryType="reply", threadId="999", threadURL=POST_URL,
                                       threadAuthor="overskin", url=POST_URL + "#c1"))
    assert rec["post_type"] == "reply" and rec["thread_id"] == "999"
    assert rec["thread_url"] == POST_URL and rec["thread_author"] == "overskin"
    assert rec["author_handle"] == "mario"  # the comment writer stays the author
    rec = normalize_bw_mention(_bw_raw(threadEntryType="post", threadId="0"))
    assert rec["post_type"] == "post" and rec["thread_id"] is None
    rec = normalize_bw_mention(_bw_raw())
    assert rec["post_type"] is None and rec["thread_url"] is None


# --- file import --------------------------------------------------------------------------------

@pytest.mark.parametrize("header,field", [
    ("Thread URL", "thread_url"), ("threadURL", "thread_url"), ("Thread Author", "thread_author"),
    ("threadAuthor", "thread_author"), ("Thread Id", "thread_id"), ("threadId", "thread_id"),
])
def test_thread_aliases(header, field):
    assert _heuristic_match(header)[0] == field


@pytest.mark.parametrize("header,field", [
    ("Author", "author_handle"), ("Url", "url"), ("Post Url", "url"), ("Full Name", "author_name"),
    ("Title", "title"), ("Thread", None), ("Thread Entry Type", None),
])
def test_neighbours_unchanged(header, field):
    assert _heuristic_match(header)[0] == field


def test_classify_uses_thread_entry_type():
    assert classify_post_type({"Thread Entry Type": "reply", "Page Type": "instagram"}) == "reply"
    assert classify_post_type({"threadEntryType": "post"}) == "post"


def test_file_import_stores_thread_fields(client):
    p = client.post("/projects", json={"name": "BWfile"}).json()
    content = ("Author,Full Text,Date,Url,Thread Entry Type,Thread Id,Thread URL,Thread Author\n"
               f"veralab,il post,2026-05-01,{POST_URL},post,0,{POST_URL},veralab\n"
               f"anna,bel prodotto,2026-05-02,{POST_URL}#c1,reply,555,{POST_URL},Veralab\n").encode()
    prev = client.post(f"/projects/{p['id']}/ingest/preview",
                       files={"files": ("bw.csv", io.BytesIO(content), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    assert mapping["Thread URL"] == "thread_url" and mapping["Thread Author"] == "thread_author"
    assert mapping["Url"] == "url" and mapping["Thread Id"] == "thread_id"
    r = client.post(f"/projects/{p['id']}/ingest/confirm",
                    json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    assert r.json()["results"][0]["rows_ok"] == 2
    rows = {x["a"]: x for x in client.get(f"/projects/{p['id']}/lens/rows").json()["rows"]}
    assert rows["veralab"]["reply"] is False and rows["veralab"]["tu"] == ""  # thread id "0" dropped
    assert rows["anna"]["reply"] is True and rows["anna"]["tu"] == "555" and rows["anna"]["ow"] == "veralab"


# --- backfill -----------------------------------------------------------------------------------

def _seed_backfill(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BW", org_id=org_id)
        s.add(p); s.flush()
        bw = Dataset(project_id=p.id, filename="brandwatch:1:2026-10-01:2026-10-23")
        other = Dataset(project_id=p.id, filename="export.csv")
        s.add_all([bw, other]); s.flush()
        rows = [
            Mention(project_id=p.id, dataset_id=bw.id, raw={"threadEntryType": "reply", "threadId": "9",
                    "threadURL": POST_URL, "threadAuthor": "veralab"}),
            Mention(project_id=p.id, dataset_id=bw.id, raw={"threadEntryType": "post", "threadId": "0",
                    "threadURL": POST_URL, "threadAuthor": "veralab"}),
            Mention(project_id=p.id, dataset_id=bw.id, raw={"threadEntryType": "reply", "threadId": "",
                    "threadURL": "", "threadAuthor": ""}),
            Mention(project_id=p.id, dataset_id=bw.id, raw={"snippet": "no thread keys"}),
            Mention(project_id=p.id, dataset_id=bw.id, raw=None),
            Mention(project_id=p.id, dataset_id=bw.id, raw=["not", "a", "dict"]),
            Mention(project_id=p.id, dataset_id=bw.id, post_type="post", thread_author="kept",
                    raw={"threadEntryType": "reply", "threadAuthor": "other"}),
            Mention(project_id=p.id, dataset_id=other.id, raw={"threadEntryType": "reply", "threadId": "1"}),
            Mention(project_id=p.id, dataset_id=other.id, thread_id="0", raw={"x": 1}),
        ]
        s.add_all(rows); s.commit()
        return p.id, [m.id for m in rows]


def test_backfill_thread_fields_is_idempotent(db_engine, db_org_id):
    pid, ids = _seed_backfill(db_engine, db_org_id)
    with db_engine.begin() as conn:
        n1 = backfill_thread_fields_from_raw(conn)
    with db_engine.begin() as conn:
        n2 = backfill_thread_fields_from_raw(conn)
    assert n1 == 3 and n2 == 0
    S = sessionmaker(bind=db_engine)
    with S() as s:
        got = {m.id: m for m in s.query(Mention).filter(Mention.project_id == pid)}
        r, p, empty, nokeys, noraw, bad, kept, other, zero = (got[i] for i in ids)
        assert (r.post_type, r.thread_id, r.thread_url, r.thread_author) == ("reply", "9", POST_URL, "veralab")
        assert (p.post_type, p.thread_id, p.thread_url, p.thread_author) == ("post", None, POST_URL, "veralab")
        assert (empty.post_type, empty.thread_id, empty.thread_url, empty.thread_author) == ("reply", None, None, None)
        assert nokeys.post_type is None and noraw.post_type is None and bad.post_type is None
        assert kept.post_type == "post" and kept.thread_author == "kept"  # filled columns never overwritten
        assert other.post_type is None  # not a Brandwatch row
        assert zero.thread_id is None   # "0" is "no thread" everywhere


# --- lens ---------------------------------------------------------------------------------------

def _dt(day):
    return datetime(2026, 3, day, 10, tzinfo=timezone.utc)


def _seed_lens(db_engine, org_id, own=None):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Lens threads", org_id=org_id)
        s.add(p); s.flush()
        cfg = copy.deepcopy(DEFAULT_INDEX_CONFIG)
        if own is not None:
            cfg["own_accounts"] = own
        s.add(IndexConfig(project_id=p.id, config=cfg))
        rows = [
            # the post of thread T1 (in the dataset, found by url)
            dict(text="Il nuovo siero", author_handle="Veralab", post_type="post", url=POST_URL,
                 external_id="bw1", thread_url=POST_URL, thread_author="Veralab", published_at=_dt(1)),
            dict(text="lo adoro", author_handle="anna", post_type="reply", thread_id="T1", url=POST_URL + "#c1",
                 thread_url=POST_URL, thread_author="veralab", published_at=_dt(2)),
            dict(text="costa troppo", author_handle="luca", post_type="reply", thread_id="T1",
                 url=POST_URL + "#c2", thread_url=POST_URL, thread_author="Veralab", published_at=_dt(2)),
            # thread T2: post not in the dataset, owner + link only
            dict(text="dove si compra?", author_handle="sara", post_type="reply", thread_id="T2",
                 url="https://www.instagram.com/p/XYZ/#c9", thread_url="https://www.instagram.com/p/XYZ/",
                 thread_author="overskin", published_at=_dt(3)),
            # reply with unknown owner (TikTok)
            dict(text="boh", author_handle="@Gino", post_type="reply", thread_id="T3", published_at=_dt(4)),
            # post_type "post" is never a reply, even with a thread id
            dict(text="post", author_handle="instagram user", post_type="post", thread_id="T9", published_at=_dt(5)),
        ]
        ids = []
        for r in rows:
            m = Mention(project_id=p.id, **r)
            s.add(m); s.flush(); ids.append(m.id)
        s.commit()
        return p.id, ids


def test_lens_rows_thread_fields_owners_and_parents(client, db_engine, db_org_id):
    pid, ids = _seed_lens(db_engine, db_org_id, own=["veralab"])
    d = client.get(f"/projects/{pid}/lens/rows").json()
    by = {x["id"]: x for x in d["rows"]}
    post, anna, luca, sara, gino, ph = (by[i] for i in ids)
    assert post["reply"] is False and post["tu"] == "" and post["ow"] == "veralab" and post["ak"] == "veralab"
    assert post["a"] == "Veralab"  # display untouched
    assert anna["reply"] is True and anna["tu"] == "T1" and anna["ow"] == "veralab" and anna["ak"] == "anna"
    assert luca["ow"] == "veralab" and sara["ow"] == "overskin"
    assert gino["reply"] is True and gino["ow"] == "" and gino["ak"] == "gino" and gino["a"] == "@Gino"
    assert ph["reply"] is False and ph["tu"] == "T9" and ph["ow"] == "" and ph["ak"] == ""
    # spellings merged, most frequent original shown, sorted by count
    assert d["owners"] == [{"k": "veralab", "n": "Veralab", "c": 3}, {"k": "overskin", "n": "overskin", "c": 1}]
    assert d["own_accounts"] == ["veralab"]
    parents = d["parents"]
    assert parents["T1"] == {"a": "Veralab", "x": "Il nuovo siero", "u": POST_URL}
    assert parents["T2"] == {"a": "overskin", "x": "", "u": "https://www.instagram.com/p/XYZ/"}
    assert "T3" not in parents  # nothing known about it
    assert "T9" not in parents


def test_lens_rows_own_accounts_default_empty(client, db_engine, db_org_id):
    pid, _ = _seed_lens(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/lens/rows").json()["own_accounts"] == []


def test_lens_posts_owner_and_parent_by_url(client, db_engine, db_org_id):
    pid, ids = _seed_lens(db_engine, db_org_id)
    out = {x["id"]: x for x in client.post(f"/projects/{pid}/lens/posts", json={"ids": ids}).json()}
    anna, sara, post = out[ids[1]], out[ids[3]], out[ids[0]]
    assert anna["reply"] is True and anna["owner"] == "veralab" and anna["thread_url"] == POST_URL
    assert anna["parent"] == {"a": "veralab", "x": "Il nuovo siero", "u": POST_URL}
    assert sara["parent"] == {"a": "overskin", "x": "", "u": "https://www.instagram.com/p/XYZ/"}
    assert post["reply"] is False and post["owner"] == "" and post["thread_url"] == "" and post["parent"] is None


# --- own_accounts config ------------------------------------------------------------------------

def _cfg(client, pid):
    return client.get(f"/projects/{pid}/index-config").json()["config"]


def test_own_accounts_validated_and_normalized(client):
    pid = client.post("/projects", json={"name": "Own"}).json()["id"]
    cfg = _cfg(client, pid)
    assert cfg.get("own_accounts", []) == []
    ok = client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, "own_accounts": [" @VeraLab ", "overskin"]}})
    assert ok.status_code == 200 and ok.json()["config"]["own_accounts"] == ["veralab", "overskin"]
    for bad in ("veralab", [1], [""], ["@"], ["x" * 61], ["a"] * 21, ["Veralab", "@veralab"]):
        r = client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, "own_accounts": bad}})
        assert r.status_code == 422, bad
    legacy = {k: v for k, v in cfg.items() if k != "own_accounts"}
    assert client.put(f"/projects/{pid}/index-config", json={"config": legacy}).status_code == 200


def test_bw_pull_stores_thread_fields(client, db_engine, db_org_id, monkeypatch):
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Pull", org_id=db_org_id)
        s.add(p); s.commit(); pid = p.id
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, pw: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    fake = [
        _bw_raw(resourceId="1", url=POST_URL, threadEntryType="post", threadId="0", threadURL=POST_URL,
                threadAuthor="veralab", author="veralab"),
        _bw_raw(resourceId="2", url=POST_URL + "#c1", snippet="bello", threadEntryType="reply",
                threadId="111", threadURL=POST_URL, threadAuthor="Veralab", author="anna"),
    ]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient", lambda token: FakeBrandwatchClient(fake))
    r = client.post(f"/projects/{pid}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2, "start_date": "2026-09-01", "end_date": "2026-10-31"})
    assert r.status_code == 202 and r.json()["inserted"] == 2
    with S() as s:
        got = {m.external_id: m for m in s.query(Mention).filter(Mention.project_id == pid)}
    assert (got["1"].post_type, got["1"].thread_id) == ("post", None)
    assert (got["2"].post_type, got["2"].thread_id, got["2"].thread_url, got["2"].thread_author) == (
        "reply", "111", POST_URL, "Veralab")
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["parents"]["111"] == {"a": "Veralab", "x": "ciao", "u": POST_URL}


# --- giro 2: RepTech, news, is_reply, owners, big backfill, thread id vs external id ------------

from app.metrics.lens import is_reply  # noqa: E402


@pytest.mark.parametrize("post_type,parent,thread_id,expected", [
    ("post", "p1", None, True),        # the parent wins (a photo/video is classified "post")
    ("repost", None, "T1", False),     # a share with a thread id is not an answer
    ("reply", None, "T1", True),
    (None, None, "T1", True),
    ("unknown", None, "T1", True),
    ("news", None, "T1", False),
    ("post", None, "T1", False),
    (None, None, "0", False),
    ("reply", None, None, True),
    (None, None, None, False),
])
def test_is_reply_cases(post_type, parent, thread_id, expected):
    assert is_reply(post_type, parent, thread_id) is expected


def test_media_pages_are_news_not_post():
    assert thread_fields_from_raw({"threadEntryType": "post", "pageType": "news"})["post_type"] == "news"
    assert thread_fields_from_raw({"threadEntryType": "post", "pageTypeName": "Blogs"})["post_type"] == "news"
    assert thread_fields_from_raw({"threadEntryType": "reply", "pageType": "forum"})["post_type"] == "reply"
    assert thread_fields_from_raw({"threadEntryType": "post", "pageType": "instagram"})["post_type"] == "post"
    rec = normalize_bw_mention(_bw_raw(threadEntryType="post", pageType="news", pageTypeName="News"))
    assert rec["post_type"] == "news"
    assert classify_post_type({"Thread Entry Type": "post"}, channel="News") == "news"
    assert classify_post_type({"Thread Entry Type": "reply"}, channel="News") == "reply"
    assert classify_post_type({"Thread Entry Type": "post", "Message Type": "Retweet"}, channel="Twitter") == "repost"
    assert classify_post_type({"Thread Entry Type": "reply"}, thread_entry=False) == "unknown"


def _project(s, org_id, kind="listening", name="P"):
    p = Project(name=name, org_id=org_id, kind=kind)
    s.add(p); s.flush()
    return p


def test_backfill_news_and_existing_news_kept(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id)
        ds = Dataset(project_id=p.id, filename="brandwatch:1:a:b"); s.add(ds); s.flush()
        art = Mention(project_id=p.id, dataset_id=ds.id, raw={"threadEntryType": "post", "pageType": "news"})
        kept = Mention(project_id=p.id, dataset_id=ds.id, post_type="news", raw={"threadEntryType": "post"})
        s.add_all([art, kept]); s.commit(); ids = (art.id, kept.id)
    with db_engine.begin() as conn:
        backfill_thread_fields_from_raw(conn)
    with S() as s:
        assert s.get(Mention, ids[0]).post_type == "news" and s.get(Mention, ids[1]).post_type == "news"


def test_backfill_leaves_reptech_projects_untouched(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id, kind="reptech", name="RT")
        ds = Dataset(project_id=p.id, filename="brandwatch:1:a:b"); s.add(ds); s.flush()
        a = Mention(project_id=p.id, dataset_id=ds.id, source_tool="brandwatch", thread_id="0",
                    raw={"threadEntryType": "reply", "threadId": "9", "threadURL": POST_URL, "threadAuthor": "x"})
        b = Mention(project_id=p.id, dataset_id=ds.id, thread_id="", raw={"threadEntryType": "post"})
        s.add_all([a, b]); s.commit(); ids = (a.id, b.id)
    with db_engine.begin() as conn:
        assert backfill_thread_fields_from_raw(conn) == 0
    with S() as s:
        a, b = s.get(Mention, ids[0]), s.get(Mention, ids[1])
        assert (a.post_type, a.thread_id, a.thread_url, a.thread_author) == (None, "0", None, None)
        assert (b.post_type, b.thread_id) == (None, "")


def test_backfill_by_source_tool_and_across_batches(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id)
        ds = Dataset(project_id=p.id, filename="mentions (5).xlsx"); s.add(ds); s.flush()
        rows = [dict(project_id=p.id, dataset_id=ds.id, source_tool="brandwatch",
                     raw={"Thread Entry Type": "reply", "Thread Id": str(i), "Thread URL": POST_URL})
                for i in range(1, 2501)]
        rows.append(dict(project_id=p.id, dataset_id=ds.id, source_tool="sprinklr",
                         raw={"threadEntryType": "reply", "threadId": "7"}))
        s.bulk_insert_mappings(Mention, rows); s.commit(); pid = p.id
    with db_engine.begin() as conn:
        assert backfill_thread_fields_from_raw(conn) == 2500
    with db_engine.begin() as conn:
        assert backfill_thread_fields_from_raw(conn) == 0
    with S() as s:
        got = s.query(Mention).filter(Mention.project_id == pid).order_by(Mention.id).all()
        assert all(m.post_type == "reply" and m.thread_url == POST_URL for m in got[:2500])
        assert got[2499].thread_id == "2500" and got[2500].post_type is None  # not Brandwatch


def test_reptech_file_import_ignores_thread_entry(client):
    p = client.post("/projects", json={"name": "RTfile", "kind": "reptech"}).json()
    content = ("Id,Author,Message,Date,Thread Entry Type,Thread Id\n"
               "1,@anna,problema,2026-05-01,reply,0\n").encode()
    prev = client.post(f"/projects/{p['id']}/ingest/preview",
                       files={"files": ("t.csv", io.BytesIO(content), "text/csv")}).json()
    fp = prev["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    client.post(f"/projects/{p['id']}/ingest/confirm",
                json={"upload_id": prev["upload_id"], "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]})
    import csv
    rows = list(csv.DictReader(io.StringIO(client.get(f"/projects/{p['id']}/export.csv").text)))
    assert rows[0]["thread_id"] == "0"  # kept as before for RepTech


def test_bw_pull_reptech_keeps_old_shape(client, db_engine, db_org_id, monkeypatch):
    from app.ingest.sources.brandwatch import FakeBrandwatchClient
    S = sessionmaker(bind=db_engine)
    with S() as s:
        pid = _project(s, db_org_id, kind="reptech", name="RTpull").id
        s.commit()
    monkeypatch.setattr("app.api.brandwatch.login_with_password", lambda e, pw: "tok")
    client.put("/me/brandwatch-token", json={"email": "u@example.com", "password": "pw"})
    fake = [_bw_raw(resourceId="2", threadEntryType="reply", threadId="111", threadURL=POST_URL, threadAuthor="v")]
    monkeypatch.setattr("app.api.brandwatch.BrandwatchClient", lambda token: FakeBrandwatchClient(fake))
    client.post(f"/projects/{pid}/sources/brandwatch/pull", json={
        "bw_project_id": 1, "bw_query_id": 2, "start_date": "2026-09-01", "end_date": "2026-10-31"})
    with S() as s:
        m = s.query(Mention).filter(Mention.project_id == pid).one()
        assert (m.post_type, m.thread_id, m.thread_url, m.thread_author) == (None, None, None, None)


def test_owners_empty_without_thread_owners(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id, name="Sprinklr")
        s.add(IndexConfig(project_id=p.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG)))
        s.add_all([Mention(project_id=p.id, author_handle="mario", post_type="post", published_at=_dt(1)),
                   Mention(project_id=p.id, author_handle="anna", parent_external_id="x", published_at=_dt(2))])
        s.commit(); pid = p.id
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["owners"] == [] and {r["ow"] for r in d["rows"]} == {"mario", ""}


def test_thread_id_never_matched_as_external_id(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id, name="Ids")
        s.add(IndexConfig(project_id=p.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG)))
        unrelated = Mention(project_id=p.id, external_id="555", text="altro post", author_handle="zz",
                            post_type="post", url="https://x.com/other", published_at=_dt(1))
        reply = Mention(project_id=p.id, post_type="reply", thread_id="555", author_handle="anna",
                        thread_url="https://www.instagram.com/p/Q/", thread_author="veralab", published_at=_dt(2))
        by_parent = Mention(project_id=p.id, parent_external_id="555", author_handle="luca", published_at=_dt(3))
        s.add_all([unrelated, reply, by_parent]); s.commit(); pid, rid = p.id, reply.id
    parents = client.get(f"/projects/{pid}/lens/rows").json()["parents"]
    # same key "555" from both: the parent_external_id one may use the external id
    assert parents["555"]["x"] == "altro post"
    out = client.post(f"/projects/{pid}/lens/posts", json={"ids": [rid]}).json()[0]
    assert out["parent"] == {"a": "veralab", "x": "", "u": "https://www.instagram.com/p/Q/"}


# --- giro 3: /lens/owners, own_accounts outside the panel cache keys -----------------------------

from app.metrics import graph_cache  # noqa: E402


def test_lens_owners_endpoint_sql_matches_payload(client, db_engine, db_org_id):
    pid, _ = _seed_lens(db_engine, db_org_id)
    graph_cache.panels.clear()
    sql = client.get(f"/projects/{pid}/lens/owners").json()          # cold: SQL GROUP BY
    assert sql == {"owners": [{"k": "veralab", "n": "Veralab", "c": 3}, {"k": "overskin", "n": "overskin", "c": 1}]}
    graph_cache.panels.clear()
    payload = client.get(f"/projects/{pid}/lens/rows").json()["owners"]
    assert payload == sql["owners"]
    assert client.get(f"/projects/{pid}/lens/owners").json()["owners"] == payload  # from the lens cache


def test_lens_owners_empty_without_thread_owners(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id, name="NoOwners")
        s.add(IndexConfig(project_id=p.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG)))
        s.add_all([Mention(project_id=p.id, author_handle="mario", post_type="post", published_at=_dt(1)),
                   Mention(project_id=p.id, author_handle="anna", parent_external_id="x", published_at=_dt(2))])
        s.commit(); pid = p.id
    assert client.get(f"/projects/{pid}/lens/owners").json() == {"owners": []}


def test_parents_beyond_top_50(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = _project(s, db_org_id, name="Many")
        s.add(IndexConfig(project_id=p.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG)))
        rows = []
        for i in range(120):
            u = f"https://www.instagram.com/p/T{i}/"
            rows.append(dict(project_id=p.id, post_type="post", author_handle="veralab", url=u,
                             text=f"post {i}", published_at=_dt(1)))
            rows.append(dict(project_id=p.id, post_type="reply", thread_id=f"T{i}", author_handle="u",
                             thread_url=u, thread_author="veralab", published_at=_dt(2)))
        s.bulk_insert_mappings(Mention, rows); s.commit(); pid = p.id
    parents = client.get(f"/projects/{pid}/lens/rows").json()["parents"]
    assert len(parents) == 120 and parents["T119"]["x"] == "post 119"


def _put(client, pid, **changes):
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    return client.put(f"/projects/{pid}/index-config", json={"config": {**cfg, **changes}})


def test_own_accounts_change_touches_only_the_lens_cache(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import warmer
    pid, _ = _seed_lens(db_engine, db_org_id)
    calls = []
    monkeypatch.setattr(warmer, "enqueue", lambda p, reason: calls.append(reason))
    import app.api.lens as L
    builds = {"n": 0}
    real = L._build_payload
    monkeypatch.setattr(L, "_build_payload", lambda *a, **k: (builds.__setitem__("n", builds["n"] + 1), real(*a, **k))[1])
    client.get(f"/projects/{pid}/lens/rows")
    client.get(f"/projects/{pid}/analytics/summary")
    from app.api.analytics import _panel_cache_key
    from sqlalchemy.orm import Session as _S
    with _S(db_engine) as s:
        cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
        summary_key_old = _panel_cache_key(s, "summary", pid, cfg)
        lens_key_old = _panel_cache_key(s, "lens-rows", pid, cfg, True, True)
    assert _put(client, pid, own_accounts=["veralab"]).status_code == 200
    assert calls == []  # no panel warm-up
    with _S(db_engine) as s:
        cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
        assert _panel_cache_key(s, "summary", pid, cfg) == summary_key_old       # other panels keep their cache
        assert _panel_cache_key(s, "lens-rows", pid, cfg, True, True) != lens_key_old
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["own_accounts"] == ["veralab"] and builds["n"] == 2  # lens payload rebuilt, not stale
    # any other key: today's behaviour (warm-up)
    assert _put(client, pid, peak_sensitivity=3.0).status_code == 200
    assert calls == ["put"]

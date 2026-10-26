import copy
from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.metrics import graph_cache
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.metrics.lens import is_media_channel, safe_url, sentiment_bucket
from app.models import IndexConfig, Mention, Organization, Project, ProjectThemes

TAX = [{"id": "cons", "name": "Consegne", "description": "", "keywords": ["consegna"]},
       {"id": "prez", "name": "Prezzi", "description": "", "keywords": ["prezzo"]}]


def _dt(day):
    return datetime(2026, 3, day, 10, tzinfo=timezone.utc)


def _seed(db_engine, org_id, *, taxonomy=False, brands=None, extra=None):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Lens", org_id=org_id)
        s.add(p); s.flush()
        cfg = copy.deepcopy(DEFAULT_INDEX_CONFIG)
        if brands:
            cfg["tracked_brands"] = brands
        s.add(IndexConfig(project_id=p.id, config=cfg))
        if taxonomy:
            s.add(ProjectThemes(project_id=p.id, themes=TAX, sample_size=1, model="m"))
        rows = [
            dict(text="Consegna in ritardo ACME", sentiment=0.9, channel="Twitter", author_handle="@mario",
                 published_at=_dt(1), likes=3, comments=2, shares=1, engagement=99.0, reach=100,
                 domain="x.com", url="https://x.com/1", external_id="e1"),
            dict(text="Il prezzo e' alto", sentiment=-0.5, channel="News", author_handle="Instagram User",
                 published_at=_dt(2), engagement=7.0, url="javascript:alert(1)", external_id="e2"),
            dict(text="ok", sentiment=0.1, channel=None, author_handle=None, published_at=_dt(3),
                 external_id="e3", post_type="reply", parent_external_id="e1", url="http://x/3"),
            dict(text="senza sentiment", sentiment=None, channel="Twitter", published_at=_dt(4),
                 external_id="e4", parent_external_id="e1"),
            dict(text="senza data", sentiment=0.9, channel="Twitter", published_at=None, external_id="e5"),
            dict(text="spam", sentiment=0.9, channel="Twitter", published_at=_dt(5), spam=True),
            dict(text="dup", sentiment=0.9, channel="Twitter", published_at=_dt(6), is_duplicate=True),
        ] + (extra or [])
        ids = []
        for r in rows:
            m = Mention(project_id=p.id, **r)
            s.add(m); s.flush(); ids.append(m.id)
        s.commit()
        return p.id, ids


def test_pure_helpers():
    assert sentiment_bucket(0.34) == "positive" and sentiment_bucket(0.33) == "neutral"
    assert sentiment_bucket(-0.34) == "negative" and sentiment_bucket(-0.33) == "neutral"
    assert sentiment_bucket(None) is None
    assert is_media_channel(" News ") and is_media_channel("Blogs") and not is_media_channel("Twitter")
    assert safe_url("https://a") == "https://a" and safe_url("javascript:1") == "" and safe_url(None) == ""


def test_rows_basic(client, db_engine, db_org_id):
    pid, ids = _seed(db_engine, db_org_id, taxonomy=True, brands=[{"name": "ACME", "keywords": ["acme"]}])
    r = client.get(f"/projects/{pid}/lens/rows")
    assert r.status_code == 200
    d = r.json()
    # spam, duplicate and no-date rows are skipped
    assert d["total"] == 4 and len(d["rows"]) == 4
    by = {x["id"]: x for x in d["rows"]}
    a, b, c, e = by[ids[0]], by[ids[1]], by[ids[2]], by[ids[3]]
    assert "q" not in a and "text" not in a
    assert a["d"] == "2026-03-01" and a["p"] == "Twitter" and a["s"] == "positive"
    assert a["t"] == ["Consegne"] and a["pr"] == ["ACME"]
    assert a["a"] == "@mario" and a["r"] == 100
    assert a["i"] == 6  # likes+comments+shares wins over engagement
    assert a["dom"] == "x.com" and a["u"] == "https://x.com/1" and a["media"] is False
    assert a["reply"] is False and a["tu"] == ""
    assert b["s"] == "negative" and b["a"] == "" and b["i"] == 7  # engagement fallback
    assert b["u"] == "" and b["media"] is True and b["t"] == ["Prezzi"] and b["pr"] == []
    assert c["p"] == "(sconosciuto)" and c["s"] == "neutral" and c["reply"] is True and c["tu"] == "e1"
    assert e["s"] is None and e["reply"] is True  # parent present
    assert d["days"] == {"first": "2026-03-01", "last": "2026-03-04"}
    assert d["themes"] == ["Consegne", "Prezzi"] and d["brands"] == ["ACME"]
    assert d["channels"] == ["(sconosciuto)", "News", "Twitter"]
    assert d["parents"]["e1"]["a"] == "@mario" and d["parents"]["e1"]["x"].startswith("Consegna")
    assert d["parents"]["e1"]["u"] == "https://x.com/1"


def test_rows_without_taxonomy_or_brands(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["themes"] == [] and d["brands"] == []
    assert all(x["t"] == [] and x["pr"] == [] for x in d["rows"])


def test_rows_empty_project(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="E", org_id=db_org_id); s.add(p); s.commit(); pid = p.id
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["rows"] == [] and d["days"] is None and d["total"] == 0 and d["parents"] == {}


def test_rows_flags(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/lens/rows?exclude_spam=false").json()["total"] == 5
    assert client.get(f"/projects/{pid}/lens/rows?exclude_duplicates=false").json()["total"] == 5
    assert client.get(f"/projects/{pid}/lens/rows?exclude_spam=false&exclude_duplicates=false").json()["total"] == 6


def test_rows_cache_hit(client, db_engine, db_org_id, monkeypatch):
    pid, _ = _seed(db_engine, db_org_id)
    import app.api.lens as lens_mod
    calls = {"n": 0}
    real = lens_mod._build_payload
    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(lens_mod, "_build_payload", counting)
    first = client.get(f"/projects/{pid}/lens/rows").json()
    second = client.get(f"/projects/{pid}/lens/rows").json()
    assert calls["n"] == 1 and first == second
    client.get(f"/projects/{pid}/lens/rows?exclude_spam=false")  # different key
    assert calls["n"] == 2


def test_cross_org_404(raw_client, auth_org, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="secret", org_id=o.id); s.add(p); s.commit(); pid = p.id
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    assert raw_client.get(f"/projects/{pid}/lens/rows").status_code == 404
    assert raw_client.post(f"/projects/{pid}/lens/posts", json={"ids": [1]}).status_code == 404


def test_posts(client, db_engine, db_org_id):
    long_text = "x" * 900
    pid, ids = _seed(db_engine, db_org_id, taxonomy=True, brands=[{"name": "ACME", "keywords": ["acme"]}],
                     extra=[dict(text=long_text, sentiment=0.5, channel="Twitter", published_at=_dt(7))])
    _, other_ids = _seed(db_engine, db_org_id)
    req = [ids[2], other_ids[0], ids[0], 999999, ids[7]]
    r = client.post(f"/projects/{pid}/lens/posts", json={"ids": req})
    assert r.status_code == 200
    out = r.json()
    assert [p["id"] for p in out] == [ids[2], ids[0], ids[7]]  # order kept, foreign/unknown dropped
    reply, first, long = out
    assert reply["reply"] is True and reply["p"] == "(sconosciuto)"
    assert reply["parent"]["a"] == "@mario" and reply["parent"]["x"].startswith("Consegna")
    assert first["parent"] is None and first["themes"] == ["Consegne"] and first["brands"] == ["ACME"]
    assert first["interactions"] == 6 and first["sv"] == 0.9 and first["s"] == "positive"
    assert len(long["text"]) == 600


def test_posts_limit(client, db_engine, db_org_id):
    pid, _ = _seed(db_engine, db_org_id)
    assert client.post(f"/projects/{pid}/lens/posts", json={"ids": list(range(300))}).status_code == 200
    r = client.post(f"/projects/{pid}/lens/posts", json={"ids": list(range(301))})
    assert r.status_code == 422 and "300" in r.json()["detail"]


def test_parents_top_50(client, db_engine, db_org_id, monkeypatch):
    import app.api.lens as lens_mod
    monkeypatch.setattr(lens_mod, "_TOP_PARENTS", 50)  # the cap still applies (default is now 300)
    extra = []
    for k in range(60):  # parent pk{k} has k+1 replies... plus the parent itself
        extra.append(dict(text=f"parent {k}", channel="Twitter", published_at=_dt(8), external_id=f"pk{k}"))
        for j in range(k % 3 + 1):
            extra.append(dict(text=f"reply {k}-{j}", channel="Twitter", published_at=_dt(9),
                              parent_external_id=f"pk{k}"))
    pid, _ = _seed(db_engine, db_org_id, extra=extra)
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert len(d["parents"]) == 50
    assert all(v["x"].startswith("parent") for k, v in d["parents"].items() if k.startswith("pk"))
    monkeypatch.setattr(lens_mod, "_TOP_PARENTS", 300)
    graph_cache.panels.clear()
    assert len(client.get(f"/projects/{pid}/lens/rows").json()["parents"]) == 61


def test_undated_counts_rows_without_date(client, db_engine, db_org_id):
    # base seed already has 1 undated valid row (e5); add a duplicate undated one and a spam undated one
    pid, _ = _seed(db_engine, db_org_id, extra=[
        dict(text="senza data dup", channel="X", published_at=None, is_duplicate=True),
        dict(text="senza data spam", channel="X", published_at=None, spam=True),
    ])
    d = client.get(f"/projects/{pid}/lens/rows").json()
    assert d["undated"] == 1
    d2 = client.get(f"/projects/{pid}/lens/rows?exclude_duplicates=false").json()
    assert d2["undated"] == 2


def test_undated_zero_without_undated_rows(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Dated", org_id=db_org_id)
        s.add(p); s.flush()
        s.add(IndexConfig(project_id=p.id, config=copy.deepcopy(DEFAULT_INDEX_CONFIG)))
        s.add(Mention(project_id=p.id, text="a", sentiment=0.1, channel="X", published_at=_dt(1)))
        s.commit()
        pid = p.id
    assert client.get(f"/projects/{pid}/lens/rows").json()["undated"] == 0


def test_cross_org_404_owners(raw_client, auth_org, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other2"); s.add(o); s.flush()
        p = Project(name="secret2", org_id=o.id); s.add(p); s.commit(); pid = p.id
    raw_client.cookies.set("ri_session", auth_org["cookie"])
    assert raw_client.get(f"/projects/{pid}/lens/owners").status_code == 404

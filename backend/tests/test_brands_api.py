from datetime import datetime, timezone

import pytest
from sqlalchemy.orm import sessionmaker

from app.ai.brand_suggest import FakeBrandSuggester, get_brand_suggester
from app.config import settings
from app.main import app
from app.models import IndexConfig, Mention, Organization, Project
from tests.test_settings_role_gate import _make_user, _set_cookie

RAW = '[{"name":"Eni","keywords":["eni"]},{"name":"Nulla","keywords":["zzzzz"]},{"name":"Enel","keywords":["enel"]}]'


class Counting(FakeBrandSuggester):
    def __init__(self, raw):
        super().__init__(raw)
        self.calls = 0

    def suggest(self, **kw):
        self.calls += 1
        return super().suggest(**kw)


class Boom:
    def suggest(self, **kw):
        raise RuntimeError("down")


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    app.dependency_overrides.pop(get_brand_suggester, None)


def _seed(db_engine, org_id, texts=("Eni ha annunciato", "bene Eni", "Enel domani", "altro")):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="B", org_id=org_id)
        s.add(p)
        s.flush()
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, channel="twitter",
                          published_at=datetime(2026, 1, 1 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _use(gen):
    app.dependency_overrides[get_brand_suggester] = lambda: gen


def test_suggest_ok_and_zero_match_discarded(client, db_engine, db_org_id):
    _use(FakeBrandSuggester(RAW))
    pid = _seed(db_engine, db_org_id)
    r = client.post(f"/projects/{pid}/brands/suggest", json={})
    assert r.status_code == 200
    body = r.json()
    by = {s["name"]: s for s in body["suggestions"]}
    assert set(by) == {"Eni", "Enel"}          # "Nulla" scartato (0 corrispondenze)
    assert by["Eni"]["sample_mentions"] == 2 and by["Enel"]["sample_mentions"] == 1
    assert body["checked"] == 4


def test_already_tracked_discarded(client, db_engine, db_org_id):
    _use(FakeBrandSuggester(RAW))
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(IndexConfig(project_id=pid, config={"tracked_brands": [{"name": "Eni", "keywords": ["eni"]}]}))
        s.commit()
    r = client.post(f"/projects/{pid}/brands/suggest", json={})
    assert [s["name"] for s in r.json()["suggestions"]] == ["Enel"]


def test_non_json_gives_empty(client, db_engine, db_org_id):
    _use(FakeBrandSuggester("mi dispiace, non so"))
    pid = _seed(db_engine, db_org_id)
    r = client.post(f"/projects/{pid}/brands/suggest", json={})
    assert r.status_code == 200 and r.json()["suggestions"] == []


def test_no_texts_does_not_call_generator(client, db_engine, db_org_id):
    gen = Counting(RAW)
    _use(gen)
    pid = _seed(db_engine, db_org_id, texts=())
    r = client.post(f"/projects/{pid}/brands/suggest", json={})
    assert r.status_code == 200 and r.json()["suggestions"] == []
    assert gen.calls == 0


def test_second_identical_call_cached(client, db_engine, db_org_id):
    gen = Counting(RAW)
    _use(gen)
    pid = _seed(db_engine, db_org_id)
    a = client.post(f"/projects/{pid}/brands/suggest", json={}).json()
    b = client.post(f"/projects/{pid}/brands/suggest", json={}).json()
    assert a == b and gen.calls == 1


def test_member_forbidden(raw_client, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="BrandOrg")
        s.add(org)
        s.flush()
        member = _make_user(s, org.id, "m@b.io", "member")
        s.commit()
        oid = org.id
    pid = _seed(db_engine, oid)
    _use(FakeBrandSuggester(RAW))
    _set_cookie(raw_client, member)
    assert raw_client.post(f"/projects/{pid}/brands/suggest", json={}).status_code == 403


def test_other_org_404(client, db_engine):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        org = Organization(name="Other")
        s.add(org)
        s.commit()
        oid = org.id
    pid = _seed(db_engine, oid)
    gen = Counting(RAW)
    _use(gen)
    assert client.post(f"/projects/{pid}/brands/suggest", json={}).status_code == 404
    assert gen.calls == 0


def test_generator_error_502(client, db_engine, db_org_id):
    _use(Boom())
    pid = _seed(db_engine, db_org_id)
    assert client.post(f"/projects/{pid}/brands/suggest", json={}).status_code == 502


def test_no_provider_409(client, db_engine, db_org_id, monkeypatch):
    from tests.test_default_model import _base
    _base(monkeypatch)
    pid = _seed(db_engine, db_org_id)     # generatore REALE: nessuna rete, solleva prima
    r = client.post(f"/projects/{pid}/brands/suggest", json={})
    assert r.status_code == 409
    assert "Nessuna chiave LLM" in r.json()["detail"]


class Seq:
    def __init__(self, raws):
        self.raws, self.calls = list(raws), 0

    def suggest(self, **kw):
        self.calls += 1
        return self.raws.pop(0)


def test_bad_answer_not_cached(client, db_engine, db_org_id):
    gen = Seq(["non json", RAW])
    _use(gen)
    pid = _seed(db_engine, db_org_id)
    assert client.post(f"/projects/{pid}/brands/suggest", json={}).json()["suggestions"] == []
    r = client.post(f"/projects/{pid}/brands/suggest", json={}).json()
    assert gen.calls == 2 and {s["name"] for s in r["suggestions"]} == {"Eni", "Enel"}


def test_verification_bounded_to_most_recent(client, db_engine, db_org_id, monkeypatch):
    from app.api import brands
    monkeypatch.setattr(brands, "_VERIFY_MAX", 3)
    _use(FakeBrandSuggester('[{"name":"Eni","keywords":["eni"]}]'))
    # giorni 1..6: i 3 piu' recenti (4,5,6) contengono Eni solo il 6
    texts = ("Eni uno", "Eni due", "Eni tre", "quattro", "cinque", "Eni sei")
    pid = _seed(db_engine, db_org_id, texts=texts)
    body = client.post(f"/projects/{pid}/brands/suggest", json={}).json()
    assert body["checked"] == 3
    assert body["suggestions"][0]["sample_mentions"] == 1

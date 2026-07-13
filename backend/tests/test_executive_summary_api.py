from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention
from app.api.analytics import get_executive_summary_generator
from app.ai.executive_summary import FakeExecutiveSummaryGenerator
from app.ai.models import NoProviderConfiguredError


class CountingFake:
    def __init__(self, result):
        self.result = result
        self.calls = 0
    def generate(self, signals, **kw):
        self.calls += 1
        return dict(self.result)


class NoProviderGen:
    def generate(self, signals, **kw):
        raise NoProviderConfiguredError("no provider")


def _seed(db_engine, db_org_id, *, n=5):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="ExecP", org_id=db_org_id)
        s.add(p); s.flush()
        for i in range(n):
            s.add(Mention(project_id=p.id, text=f"colazione {i}", channel="twitter",
                          sentiment=0.5, published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_exec_summary_ok(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1", "b2"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r.status_code == 200
    body = r.json()
    assert body["headline"] == "H"
    assert body["bullets"] == ["b1", "b2"]
    assert "needs_generation" in body
    assert fake.calls == 1
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_cache_hit_no_rebill(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    client.get(f"/projects/{pid}/analytics/executive-summary")
    client.get(f"/projects/{pid}/analytics/executive-summary")
    assert fake.calls == 1   # 2ª chiamata dalla cache, generator NON richiamato
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_empty_is_static_no_llm(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "H", "bullets": ["b1"]})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    # canale inesistente → zero righe → statico, generator NON chiamato
    r = client.get(f"/projects/{pid}/analytics/executive-summary", params={"channel": "nope"})
    assert r.status_code == 200
    assert r.json()["bullets"] == []
    assert fake.calls == 0
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_no_provider_409(client, db_engine, db_org_id):
    app.dependency_overrides[get_executive_summary_generator] = lambda: NoProviderGen()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r.status_code == 409
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_empty_coerce_502_not_cached(client, db_engine, db_org_id):
    fake = CountingFake({"headline": "", "bullets": []})
    app.dependency_overrides[get_executive_summary_generator] = lambda: fake
    pid = _seed(db_engine, db_org_id)
    r1 = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r1.status_code == 502
    r2 = client.get(f"/projects/{pid}/analytics/executive-summary")
    assert r2.status_code == 502
    assert fake.calls == 2   # non cachato → generator richiamato al retry
    app.dependency_overrides.pop(get_executive_summary_generator, None)


def test_exec_summary_unknown_brand_422(client, db_engine, db_org_id):
    app.dependency_overrides[get_executive_summary_generator] = lambda: FakeExecutiveSummaryGenerator({"headline": "H", "bullets": ["b"]})
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/executive-summary", params={"brand": "Inesistente"})
    assert r.status_code == 422
    app.dependency_overrides.pop(get_executive_summary_generator, None)

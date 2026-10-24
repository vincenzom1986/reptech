"""Il filtro globale `brand` vale anche per Temi (breakdown, conversazioni, grafo) e Chiedi ai dati."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.ai.ask import FakeAskGenerator
from app.models import Mention, Project, ProjectThemes

TEXTS = [
    "controlli ADM in porto",   # brand, porto
    "ADM pubblica il bando",    # brand, bando
    "nave in porto oggi",       # porto
    "gara e bando comunale",    # bando
    "porto e bando insieme",    # porto + bando
]
BRANDS = [
    {"name": "ADM", "keywords": ["adm"]},
    {"name": "Tutti", "keywords": ["porto", "bando"]},
    {"name": "Ghost", "keywords": ["zzzzz"]},
]


def _seed(client, db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BrandThemes", org_id=org_id)
        s.add(p)
        s.flush()
        s.add(ProjectThemes(project_id=p.id, sample_size=5, model="fake", themes=[
            {"id": "porto", "name": "Porto", "description": "", "keywords": ["porto", "nave"]},
            {"id": "bando", "name": "Bando", "description": "", "keywords": ["bando", "gara"]},
        ]))
        for i, t in enumerate(TEXTS):
            s.add(Mention(project_id=p.id, text=t, channel="tw", author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=0.5,
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    assert client.put(f"/projects/{pid}/index-config",
                      json={"config": {**cfg, "tracked_brands": BRANDS}}).status_code == 200
    return pid


def _volumes(themes_body):
    return {t["id"]: t["volume"] for t in themes_body["themes"]}


def test_themes_respect_brand(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    all_ = client.get(f"/projects/{pid}/themes").json()
    adm = client.get(f"/projects/{pid}/themes?brand=ADM").json()
    assert _volumes(all_) == {"porto": 3, "bando": 3}
    assert _volumes(adm) == {"porto": 1, "bando": 1}


def test_themes_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes?brand=Ignoto").status_code == 422


def test_themes_brand_matching_everything_equals_no_brand(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes?brand=Tutti").json() == client.get(f"/projects/{pid}/themes").json()


def test_themes_zero_match_brand_is_empty_not_error(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/themes?brand=Ghost")
    assert r.status_code == 200
    assert all(v == 0 for v in _volumes(r.json()).values())


def test_theme_mentions_respect_brand(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/themes/porto/mentions").json()["total"] == 3
    body = client.get(f"/projects/{pid}/themes/porto/mentions?brand=adm").json()
    assert body["total"] == 1
    assert [m["text"] for m in body["mentions"]] == ["controlli ADM in porto"]
    assert client.get(f"/projects/{pid}/themes/porto/mentions?brand=Ignoto").status_code == 422


def test_theme_network_respects_brand(client, db_engine, db_org_id):
    pid = _seed(client, db_engine, db_org_id)
    full = client.get(f"/projects/{pid}/analytics/theme-network").json()
    adm = client.get(f"/projects/{pid}/analytics/theme-network?brand=ADM").json()
    assert {n["id"]: n["volume"] for n in full["nodes"]} == {"porto": 3, "bando": 3}
    assert {n["id"]: n["volume"] for n in adm["nodes"]} == {"porto": 1, "bando": 1}
    assert client.get(f"/projects/{pid}/analytics/theme-network?brand=Ignoto").status_code == 422


class _CapturingAsk(FakeAskGenerator):
    def __init__(self):
        super().__init__()
        self.context = None

    def answer(self, question, context, model=None, db=None, org_id=None):
        self.context = context
        return super().answer(question, context, model=model, db=db, org_id=org_id)


def test_ask_respects_brand(client, db_engine, db_org_id):
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed(client, db_engine, db_org_id)
    gen = _CapturingAsk()
    app.dependency_overrides[get_ask_generator] = lambda: gen
    try:
        body = client.post(f"/projects/{pid}/ask?brand=ADM", json={"question": "come va?"}).json()
        assert gen.context["totals"]["mentions"] == 2
        assert body["used_filter"]["brand"] == "ADM"
        client.post(f"/projects/{pid}/ask", json={"question": "come va?"})
        assert gen.context["totals"]["mentions"] == 5
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()


def test_ask_unknown_brand_422_before_llm(client, db_engine, db_org_id):
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed(client, db_engine, db_org_id)
    gen = _CapturingAsk()
    app.dependency_overrides[get_ask_generator] = lambda: gen
    try:
        r = client.post(f"/projects/{pid}/ask?brand=Ignoto", json={"question": "x"})
        assert r.status_code == 422
        assert gen.calls == []
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()

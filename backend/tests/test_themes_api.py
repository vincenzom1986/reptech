from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        # testi che contengono le keyword del FakeThemeGenerator del conftest (consegna / prezzo)
        s.add_all([
            Mention(project_id=p.id, text="consegna in ritardo", sentiment=-1.0, reach=10, channel="x",
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="prezzo troppo alto", sentiment=-0.5, reach=5, channel="x",
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_get_themes_needs_generation_when_absent(client):
    p = client.post("/projects", json={"name": "x"}).json()
    body = client.get(f"/projects/{p['id']}/themes").json()
    assert body["needs_generation"] is True
    assert body["themes"] == []


def test_generate_then_get_themes(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    gen = client.post(f"/projects/{pid}/themes/generate")
    assert gen.status_code == 200
    assert any(t["id"] == "consegne" for t in gen.json()["themes"])
    body = client.get(f"/projects/{pid}/themes").json()
    assert body["needs_generation"] is False
    assert body["total"] == 2
    consegne = next(t for t in body["themes"] if t["id"] == "consegne")
    assert consegne["volume"] == 1
    assert body["meta"]["focus"] == "emergent"


def test_generate_themes_empty_project_422(client):
    p = client.post("/projects", json={"name": "NoData"}).json()
    r = client.post(f"/projects/{p['id']}/themes/generate")
    assert r.status_code == 422


def test_generate_themes_llm_error_502(client, db_engine, db_org_id):
    from app.api.themes import get_theme_generator
    from app.ai.themes import FakeThemeGenerator
    from app.main import app

    pid = _seed(db_engine, db_org_id)

    class _Raising:
        def generate(self, sample, model=None):
            raise RuntimeError("no key")

    app.dependency_overrides[get_theme_generator] = lambda: _Raising()
    try:
        r = client.post(f"/projects/{pid}/themes/generate?model=foo/unknown")
        assert r.status_code == 502
    finally:
        app.dependency_overrides[get_theme_generator] = lambda: FakeThemeGenerator([
            {"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna", "spedizione", "ritardo"]},
            {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "costo", "caro"]},
        ])


def test_weak_signal_config_validation_rejects_bad_focus(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    bad = {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "weak_signal": {"focus": "nope"},
    }
    r = client.put(f"/projects/{pid}/index-config", json={"config": bad})
    assert r.status_code == 422


def test_themes_cached_and_invalidated_by_regeneration(client, db_engine, db_org_id, monkeypatch):
    import app.api.themes as themes_api
    pid = _seed(db_engine, db_org_id)
    client.post(f"/projects/{pid}/themes/generate")
    calls = {"n": 0}
    real = themes_api.theme_breakdown

    def wrapper(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(themes_api, "theme_breakdown", wrapper)
    b1 = client.get(f"/projects/{pid}/themes").json()
    b2 = client.get(f"/projects/{pid}/themes").json()
    assert b1 == b2 and calls["n"] == 1        # seconda dal panel cache
    client.post(f"/projects/{pid}/themes/generate")  # tax_ver cambia
    client.get(f"/projects/{pid}/themes")
    assert calls["n"] == 2                      # invalidata

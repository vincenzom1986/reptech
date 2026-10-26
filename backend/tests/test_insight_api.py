from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_post_then_get_insight(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    gen = client.post(f"/projects/{pid}/insight")
    assert gen.status_code == 200
    assert gen.json()["content"]["summary"] == "fake"
    got = client.get(f"/projects/{pid}/insight")
    assert got.json()["content"]["summary"] == "fake"


def test_get_insight_none_when_absent(client):
    p = client.post("/projects", json={"name": "Empty"}).json()
    assert client.get(f"/projects/{p['id']}/insight").json() is None


def test_post_insight_empty_project_has_caveat(client):
    p = client.post("/projects", json={"name": "NoData"}).json()
    body = client.post(f"/projects/{p['id']}/insight").json()
    assert body["content"]["caveats"]


def test_post_insight_llm_error_returns_502(client, db_engine, db_org_id):
    from app.api.output import get_insight_generator
    from app.main import app

    class _Raising:
        def generate(self, digest):
            raise RuntimeError("no key")

    # seed one mention so rows is non-empty (reaches the generator)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="x", sentiment=1.0, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id

    app.dependency_overrides[get_insight_generator] = lambda: _Raising()
    try:
        resp = client.post(f"/projects/{pid}/insight")
        assert resp.status_code == 502
    finally:
        # restore the conftest fake override so other tests are unaffected
        from app.ai.insight import FakeInsightGenerator
        app.dependency_overrides[get_insight_generator] = lambda: FakeInsightGenerator(
            {"summary": "fake", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
        )


def test_insight_passes_model_to_generator(client, db_engine, db_org_id):
    from app.api.output import get_insight_generator
    from app.main import app

    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="ciao", sentiment=0.0,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id

    captured = {}
    class RecGen:
        def generate(self, digest, *, model=None, db=None, org_id=None):
            captured["model"] = model
            return {"summary": "ok", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
    app.dependency_overrides[get_insight_generator] = lambda: RecGen()

    r = client.post(f"/projects/{pid}/insight?model=anthropic/claude-haiku-4-5-20251001")
    assert r.status_code == 200
    assert captured["model"] == "anthropic/claude-haiku-4-5-20251001"


def test_insight_remembers_how_many_mentions_it_was_made_on(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.post(f"/projects/{pid}/insight").json()
    assert body["mentions_saved"] == 1 and body["mentions_now"] == 1


def test_insight_reports_when_data_grew_after_generation(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    client.post(f"/projects/{pid}/insight")
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        s.add(Mention(project_id=pid, text="new", channel="x", published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)))
        s.add(Mention(project_id=pid, text="spam", channel="x", spam=True, published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)))
        s.commit()
    got = client.get(f"/projects/{pid}/insight").json()
    assert got["mentions_saved"] == 1 and got["mentions_now"] == 2      # lo spam non conta


def test_legacy_insight_without_saved_count(client, db_engine, db_org_id):
    from app.models import AiInsight
    pid = _seed(db_engine, db_org_id)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        s.add(AiInsight(project_id=pid, filters={"from": None, "to": None, "channel": None},
                        content={"summary": "old", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}))
        s.commit()
    got = client.get(f"/projects/{pid}/insight").json()
    assert got["mentions_saved"] is None and got["mentions_now"] == 1

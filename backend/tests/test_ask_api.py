from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.ask import validate_filter
from app.models import Mention, Project


def test_validate_filter_drops_unknown_channel_and_clamps_dates():
    out = validate_filter(
        {"from": "2020-01-01", "to": "2099-12-31", "channel": "NOPE"},
        channels=["TWITTER", "WEB"],
        date_min="2026-05-01T00:00:00+00:00", date_max="2026-05-10T00:00:00+00:00",
        fallback={"from": None, "to": None, "channel": None},
    )
    assert out["channel"] is None       # canale ignoto scartato
    assert out["from"] == "2026-05-01"  # clamp al minimo
    assert out["to"] == "2026-05-10"    # clamp al massimo


def test_validate_filter_canonicalizes_channel_case_insensitive():
    out = validate_filter({"channel": "twitter"}, ["TWITTER"], None, None,
                          {"from": None, "to": None, "channel": None})
    assert out["channel"] == "TWITTER"


def test_validate_filter_falls_back_when_extraction_empty():
    out = validate_filter({"from": None, "to": None, "channel": None}, ["X"], None, None,
                          {"from": "2026-05-01", "to": None, "channel": "X"})
    assert out == {"from": "2026-05-01", "to": None, "channel": "X"}


def _seed(db_engine, db_org_id, with_data=True):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        if with_data:
            s.add(Mention(project_id=p.id, text="ciao", channel="TWITTER", sentiment=1.0,
                          published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_ask_returns_answer_and_used_filter(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.post(f"/projects/{pid}/ask", json={"question": "qual è il sentiment?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "risposta fake"   # dal FakeAskGenerator del conftest
    assert "used_filter" in body and "caveats" in body


def test_ask_empty_slice_short_circuits(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id, with_data=False)  # progetto senza mention
    body = client.post(f"/projects/{pid}/ask", json={"question": "qualcosa"}).json()
    assert body["answer"].startswith("Nessun dato")   # corto-circuito, niente "risposta fake"


def test_ask_unknown_model_returns_502(client, db_engine, db_org_id):
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed(db_engine, db_org_id)

    class _Raising:
        def extract_filter(self, *a, **k):
            raise RuntimeError("no key")
        def answer(self, *a, **k):
            raise RuntimeError("no key")

    app.dependency_overrides[get_ask_generator] = lambda: _Raising()
    try:
        r = client.post(f"/projects/{pid}/ask?model=foo/unknown", json={"question": "x"})
        assert r.status_code == 502
    finally:
        from app.ai.ask import FakeAskGenerator
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()


def test_validate_brands_dedup_trim_cap():
    from app.api.ask import _validate_brands
    assert _validate_brands(["Eni", " eni ", "Enel", "", None, "Eni"]) == ["Eni", "Enel"]
    assert _validate_brands(["b1", "b2", "b3", "b4", "b5", "b6", "b7"]) == ["b1", "b2", "b3", "b4", "b5", "b6"]
    assert _validate_brands("notalist") == []


def _seed_brands(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="BC", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, text="Eni sale", channel="WEB", sentiment=1.0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Eni cresce", channel="WEB", sentiment=1.0,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Eni e Enel", channel="WEB", sentiment=0.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Enel", channel="WEB", sentiment=-1.0,
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_ask_brand_comparison_two_brands(client, db_engine, db_org_id):
    from app.ai.ask import FakeAskGenerator
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed_brands(db_engine, db_org_id)
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator(filter={"brands": ["Eni", "Enel"]})
    try:
        body = client.post(f"/projects/{pid}/ask", json={"question": "confronta Eni e Enel"}).json()
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
    comp = body["comparison"]
    assert comp is not None
    assert [c["brand"] for c in comp] == ["Eni", "Enel"]      # Eni 3 > Enel 2
    assert comp[0]["volume"] == 3 and comp[0]["share_of_voice"] == 60.0
    assert comp[1]["volume"] == 2 and comp[1]["share_of_voice"] == 40.0


def test_ask_single_brand_no_comparison(client, db_engine, db_org_id):
    from app.ai.ask import FakeAskGenerator
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed_brands(db_engine, db_org_id)
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator(filter={"brands": ["Eni"]})
    try:
        body = client.post(f"/projects/{pid}/ask", json={"question": "quanto si parla di Eni?"}).json()
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
    assert body["comparison"] is None


def test_ask_no_brands_comparison_null(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)  # FakeAskGenerator del conftest: nessun brand
    body = client.post(f"/projects/{pid}/ask", json={"question": "che sentiment?"}).json()
    assert body["comparison"] is None

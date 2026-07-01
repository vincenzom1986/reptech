from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.metrics import graph_cache
from app.metrics.themes import theme_network
from app.models import Project, Mention, ProjectThemes
import app.api.analytics as analytics


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="TN", org_id=org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, sample_size=2, model="fake", themes=[
            {"id": "colazione", "name": "Colazione", "description": "", "keywords": ["colazione", "latte"]},
            {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "caro"]},
        ]))
        texts = ["colazione con latte", "prezzo caro della colazione", "latte fresco", "che prezzo!"]
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, channel="tw",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_default_open_has_no_subnodes(client, db_engine, db_org_id):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/theme-network").json()
    assert body["needs_generation"] is False
    assert body["nodes"]                      # nodi presenti
    assert body["subnodes"] == [] and body["subedges"] == []


def test_subnodes_param_populates(client, db_engine, db_org_id):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/theme-network", params={"subnodes": "true"}).json()
    labels = {s["label"] for s in body["subnodes"]}
    assert "latte" in labels and "colazione" in labels      # sotto-nodi keyword reali
    assert body["subedges"]


def test_second_call_served_from_cache(client, db_engine, db_org_id, monkeypatch):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    calls = {"n": 0}
    real = theme_network
    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(analytics, "theme_network", counting)
    client.get(f"/projects/{pid}/analytics/theme-network")
    client.get(f"/projects/{pid}/analytics/theme-network")
    assert calls["n"] == 1                    # 2ª chiamata dalla cache


def test_include_subnodes_flag_pure():
    rows = [
        {"text": "colazione latte", "sentiment": 0.5, "reach": 10, "media_type": None, "post_type": None},
        {"text": "prezzo caro", "sentiment": -0.5, "reach": 5, "media_type": None, "post_type": None},
    ]
    tax = [
        {"id": "colazione", "name": "Colazione", "keywords": ["colazione", "latte"]},
        {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]},
    ]
    name_by_id = {"colazione": "Colazione", "prezzi": "Prezzi"}
    full = theme_network(rows, tax, name_by_id, 1, include_subnodes=True)
    lean = theme_network(rows, tax, name_by_id, 1, include_subnodes=False)
    assert full["nodes"] == lean["nodes"]
    assert full["edges"] == lean["edges"]
    assert full["stats"] == lean["stats"]
    assert lean["subnodes"] == [] and lean["subedges"] == []
    assert len(full["subnodes"]) > 0          # non tautologico

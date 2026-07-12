"""Parita' byte-identica tra il fast-path materializzato (brand_store.load_brand_ids)
e lo scan live (assign_themes su tutte le righe del progetto), sui pannelli
Dashboard filtrati per brand. Stesso pattern di test_theme_store_parity.py."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project

ADM = {"name": "ADM", "keywords": ["adm", "agenzia dogane"]}


def _seed_project(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="BrandParity", org_id=db_org_id)
        s.add(p)
        s.flush()
        texts = [
            ("l'agenzia dogane pubblica il bando", 0.9),
            ("controlli ADM in porto", -0.9),
            ("admin di sistema aggiornato", 0.1),   # NON matcha (parola intera)
            ("giornata di sole senza brand", 0.5),
            ("ADM annuncia nuove regole doganali", 0.3),
            ("nulla di rilevante qui", -0.2),
        ]
        for i, (text, sent) in enumerate(texts):
            s.add(Mention(project_id=p.id, text=text, author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=sent, channel="tw",
                          likes=i, reach=10 * i,
                          published_at=datetime(2026, 1, 5 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config",
                   json={"config": {**cfg, "tracked_brands": [ADM]}})
    assert r.status_code == 200
    return pid


def _legacy_scan(db, project_id, brand_key):
    from sqlalchemy import select
    from app.metrics.themes import assign_themes
    from app.models.index_config import IndexConfig
    from app.models.mention import Mention
    cfg = db.query(IndexConfig).filter(IndexConfig.project_id == project_id).first()
    entry = next(b for b in cfg.config["tracked_brands"]
                 if b["name"].strip().lower() == brand_key)
    rows = [{"id": i, "text": t} for i, t in db.execute(
        select(Mention.id, Mention.text).where(Mention.project_id == project_id))]
    by_brand, _ = assign_themes(rows, [{"id": "b0", "name": entry["name"], "keywords": entry["keywords"]}])
    return [r["id"] for r in by_brand.get("b0", [])]


def _both(client, monkeypatch, url):
    from app.metrics import graph_cache
    fast = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()
    graph_cache.brand_ids.clear()          # <-- OBBLIGATORIO: altrimenti il passaggio live e' un hit
    monkeypatch.setattr("app.metrics.brand_store.load_brand_ids", _legacy_scan)
    live = client.get(url).json()
    return fast, live


def test_parity_summary(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/summary?brand=ADM")
    assert fast == live


def test_parity_overview(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/overview?brand=ADM")
    assert fast == live


def test_parity_indices(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/indices?brand=ADM")
    assert fast == live


def test_parity_entities(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/entities?brand=ADM")
    assert fast == live


def test_unknown_brand_422(client, db_engine, db_org_id):
    pid = _seed_project(client, db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/analytics/summary?brand=Ignoto").status_code == 422


def test_zero_match_brand_200_empty(client, db_engine, db_org_id):
    pid = _seed_project(client, db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config",
                   json={"config": {**cfg, "tracked_brands": [
                       {"name": "Ghost", "keywords": ["inesistenteparolachiave"]}]}})
    assert r.status_code == 200
    r = client.get(f"/projects/{pid}/analytics/summary?brand=Ghost")
    assert r.status_code == 200
    assert r.json()["total_mentions"] == 0

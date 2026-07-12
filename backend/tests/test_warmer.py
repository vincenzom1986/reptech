"""Warmer: warm_project popola la panels cache; enqueue dedup; trigger; errori non fatali."""
import io

import pytest
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.metrics import graph_cache, warmer
from app.models import Mention, Project


def _seed_project(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Parity", org_id=db_org_id)
        s.add(p); s.flush()
        texts = ["la consegna e' in ritardo", "spedizione veloce", "prezzo troppo caro",
                 "costo giusto", "nulla di che", "consegna e prezzo entrambi male"]
        for i, t in enumerate(texts):
            from datetime import datetime, timezone
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=[0.9, 0.5, -0.9, 0.2, 0.0, -0.5][i], channel="tw",
                          likes=i, reach=10 * i,
                          published_at=datetime(2026, 1, 5 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    assert client.post(f"/projects/{pid}/themes/generate").status_code == 200
    return pid


@pytest.fixture(autouse=True)
def _reset_warmer():
    warmer._queue.clear(); warmer._queued.clear()
    yield
    warmer._queue.clear(); warmer._queued.clear()


def test_warm_project_populates_panels(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)
    assert out["overview"] == "ok" and out["themes"] == "ok" and out["wordcloud"] == "ok"
    # prova del cache-hit: il compute sottostante non deve piu' essere chiamato
    from app.api import analytics
    monkeypatch.setattr(analytics, "sql_overview",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("MISS")))
    assert client.get(f"/projects/{pid}/analytics/overview").status_code == 200


def test_warm_project_error_not_fatal(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    from app.api import analytics
    monkeypatch.setattr(analytics, "sql_overview",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    graph_cache.panels.clear(); graph_cache.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)
    assert out["overview"] == "error" and out["entities"] == "ok"


def test_warm_brand_variants(client, db_engine, db_org_id, monkeypatch):
    """Con tracked_brands configurati il warm scalda anche summary?brand=."""
    pid = _seed_project(client, db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    resp = client.put(
        f"/projects/{pid}/index-config",
        json={"config": {**cfg, "tracked_brands": [{"name": "Consegne", "keywords": ["consegna"]}]}},
    )
    assert resp.status_code == 200
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid, rebuild_brands=True)
    assert out["brand_store"] == "ok"
    assert out["summary_lite[Consegne]"] == "ok"
    assert out["overview[Consegne]"] == "ok"
    # prova del cache-hit sulla variante brand: il compute sottostante non deve
    # piu' essere chiamato (il warm ha gia' popolato la chiave brand=Consegne)
    from app.api import analytics
    monkeypatch.setattr(analytics, "sql_summary",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("MISS")))
    resp2 = client.get(f"/projects/{pid}/analytics/summary",
                       params={"brand": "Consegne", "lite": "true"})
    assert resp2.status_code == 200


def test_warm_startup_rebuilds_brand_store_when_tracked(client, db_engine, db_org_id):
    """Startup (rebuild_brands=False) ma con tracked_brands configurati → il warmer
    ricostruisce lo store brand EARLY (non solo tardi/lazy via i brand-variant):
    out['brand_store']=='ok' e mention_brand risulta popolato."""
    pid = _seed_project(client, db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    assert client.put(
        f"/projects/{pid}/index-config",
        json={"config": {**cfg, "tracked_brands": [{"name": "Consegne", "keywords": ["consegna"]}]}},
    ).status_code == 200
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)  # default rebuild_brands=False (percorso startup)
    assert out["brand_store"] == "ok"
    from app.models.mention_brand import MentionBrand
    with S() as s:
        n = (s.query(MentionBrand)
             .filter(MentionBrand.project_id == pid, MentionBrand.brand_key == "consegne")
             .count())
    assert n == 2  # "la consegna e' in ritardo" + "consegna e prezzo entrambi male"


def test_warm_skips_brand_rebuild_without_tracked(client, db_engine, db_org_id):
    """Nessun tracked_brands + rebuild_brands=False → nessun rebuild brand
    (chiave 'brand_store' assente): comportamento invariato per progetti senza brand."""
    pid = _seed_project(client, db_engine, db_org_id)
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    S = sessionmaker(bind=db_engine)
    with S() as s:
        out = warmer.warm_project(s, pid)
    assert "brand_store" not in out


def test_enqueue_dedup_and_flag(monkeypatch):
    monkeypatch.setattr(warmer, "_ensure_worker", lambda: None)
    assert warmer.enqueue(1, "test") is False          # warmup_enabled False in conftest
    monkeypatch.setattr(settings, "warmup_enabled", True)
    assert warmer.enqueue(1, "test") is True
    assert warmer.enqueue(1, "again") is False         # dedup stesso progetto
    assert warmer.enqueue(2, "test") is True
    assert list(warmer._queue) == [(1, "test"), (2, "test")]


def test_put_index_config_enqueues(client, monkeypatch):
    calls = []
    monkeypatch.setattr("app.metrics.warmer.enqueue", lambda pid, reason: calls.append((pid, reason)))
    pid = client.post("/projects", json={"name": "warmput"}).json()["id"]
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config",
               json={"config": {**cfg, "tracked_brands": [{"name": "X", "keywords": ["x"]}]}})
    assert calls[-1] == (pid, "config")                # firma brand cambiata
    cfg2 = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config", json={"config": {**cfg2, "peak_sensitivity": 3.0}})
    assert calls[-1] == (pid, "put")                   # brand invariati


def test_ingest_confirm_enqueues(client, monkeypatch):
    calls = []
    monkeypatch.setattr("app.metrics.warmer.enqueue", lambda pid, reason: calls.append((pid, reason)))
    # riusa il percorso preview+confirm minimo di test_ingest_confirm_api.py (CSV piccolo)
    project = client.post("/projects", json={"name": "WarmIngest"}).json()
    csv = b"Author,Message,Sentiment,Likes,Date\n@joe,love it,positive,5,2026-05-01\n@ann,hate it,negative,0,2026-05-02\n"
    preview = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("export.csv", io.BytesIO(csv), "text/csv")},
    ).json()
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]},
    )
    assert resp.status_code == 200
    assert "ingest" in [r for _, r in calls]

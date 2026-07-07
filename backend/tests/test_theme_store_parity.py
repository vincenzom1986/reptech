from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app.models import Mention, MentionTheme, Project, ProjectThemes


def _seed_project(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="Parity", org_id=db_org_id)
        s.add(p); s.flush()
        texts = ["la consegna e' in ritardo", "spedizione veloce", "prezzo troppo caro",
                 "costo giusto", "nulla di che", "consegna e prezzo entrambi male"]
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, author_handle=f"@u{i}", url=f"http://x/{i}",
                          sentiment=[0.9, 0.5, -0.9, 0.2, 0.0, -0.5][i], channel="tw",
                          likes=i, reach=10 * i,
                          published_at=datetime(2026, 1, 5 + i, tzinfo=timezone.utc)))
        s.commit()
        pid = p.id
    assert client.post(f"/projects/{pid}/themes/generate").status_code == 200
    return pid


def _force_live(monkeypatch):
    # loader -> None ovunque e' consumato: ogni consumer ricade sull'oracolo live
    import app.api.themes as themes_api
    import app.api.analytics as analytics_api
    import app.metrics.sql_summary as sqlsum
    for mod in (themes_api, analytics_api, sqlsum):
        if hasattr(mod, "load_theme_assignments"):
            monkeypatch.setattr(mod, "load_theme_assignments", lambda *a, **k: None)
    monkeypatch.setattr("app.metrics.theme_store.load_theme_assignments", lambda *a, **k: None)


def _both(client, monkeypatch, url):
    from app.metrics import graph_cache
    fast = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()
    _force_live(monkeypatch)
    live = client.get(url).json()
    return fast, live


def test_parity_themes_section(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(client, db_engine, db_org_id)
    fast, live = _both(client, monkeypatch, f"/projects/{pid}/themes")
    assert fast == live


def test_parity_momentum(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/momentum?from=2026-01-08&to=2026-01-11"
    fast = client.get(url).json()
    graph_cache.panels.clear()
    _force_live(monkeypatch)
    live = client.get(url).json()
    assert fast == live


def test_parity_theme_network(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    fast = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    graph_cache.clear()          # la cache del network servirebbe il fast anche al live
    _force_live(monkeypatch)
    live = client.get(f"/projects/{pid}/analytics/theme-network?subnodes=1").json()
    assert fast == live


def test_parity_summary_theme_context(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    fast = client.get(f"/projects/{pid}/analytics/summary").json()
    graph_cache.panels.clear()
    _force_live(monkeypatch)
    live = client.get(f"/projects/{pid}/analytics/summary").json()
    assert fast == live


def test_parity_peak_details(client, db_engine, db_org_id, monkeypatch):
    from app.metrics import graph_cache
    pid = _seed_project(client, db_engine, db_org_id)
    wk = "2026-01-05"
    u1 = f"/projects/{pid}/analytics/interaction-peak?week_start={wk}"
    u2 = f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative"
    f1, f2 = client.get(u1).json(), client.get(u2).json()
    graph_cache.panels.clear()
    _force_live(monkeypatch)
    assert client.get(u1).json() == f1
    assert client.get(u2).json() == f2


def test_fast_path_skips_live_matching(client, db_engine, db_org_id, monkeypatch):
    import app.metrics.themes as themes_mod
    pid = _seed_project(client, db_engine, db_org_id)
    calls = {"n": 0}
    real = themes_mod.assign_themes

    def wrapper(rows, taxonomy):
        calls["n"] += 1
        return real(rows, taxonomy)

    monkeypatch.setattr(themes_mod, "assign_themes", wrapper)
    r = client.get(f"/projects/{pid}/themes")
    assert r.status_code == 200
    assert calls["n"] == 0        # sezione Temi serve dal materializzato: zero match live

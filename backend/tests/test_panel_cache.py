from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

import app.api.analytics as analytics_mod
from app.models import Mention, Project


def _seed(db_engine, org_id, n=3):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="CacheProj", org_id=org_id)
        s.add(p)
        s.flush()
        for i in range(n):
            s.add(Mention(project_id=p.id, text=f"post numero {i} su adm", author_handle=f"@u{i}",
                          url=f"http://x/{i}", sentiment=0.5, channel="tw", reach=10,
                          published_at=datetime(2026, 1, 10 + i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def _add_mention(db_engine, pid):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        s.add(Mention(project_id=pid, text="nuovo post", author_handle="@new",
                      url="http://x/new", sentiment=0.1, channel="tw",
                      published_at=datetime(2026, 1, 20, tzinfo=timezone.utc)))
        s.commit()


def _counting(monkeypatch, name, mod=analytics_mod):
    real = getattr(mod, name)
    calls = {"n": 0}

    def wrapper(*args, **kwargs):
        calls["n"] += 1
        return real(*args, **kwargs)

    monkeypatch.setattr(mod, name, wrapper)
    return calls


def test_summary_second_call_is_cached_and_identical(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    b1 = client.get(f"/projects/{pid}/analytics/summary").json()
    b2 = client.get(f"/projects/{pid}/analytics/summary").json()
    assert b1 == b2
    assert calls["n"] == 1


def test_summary_lite_and_full_have_distinct_cache_keys(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary?lite=true")
    client.get(f"/projects/{pid}/analytics/summary")
    client.get(f"/projects/{pid}/analytics/summary?lite=true")
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # una per variante, poi cache


def test_overview_and_indices_cached(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    c_over = _counting(monkeypatch, "sql_overview")
    c_idx = _counting(monkeypatch, "sql_indices")
    for _ in range(2):
        client.get(f"/projects/{pid}/analytics/overview")
        client.get(f"/projects/{pid}/analytics/indices")
    assert c_over["n"] == 1 and c_idx["n"] == 1


def test_new_mention_invalidates(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary")
    _add_mention(db_engine, pid)
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # data_ver cambiato -> ricalcolo


def test_config_change_invalidates(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sql_summary")
    client.get(f"/projects/{pid}/analytics/summary")
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    cfg["peak_sensitivity"] = 3.0
    assert client.put(f"/projects/{pid}/index-config", json={"config": cfg}).status_code == 200
    client.get(f"/projects/{pid}/analytics/summary")
    assert calls["n"] == 2  # config_hash cambiato -> ricalcolo


def test_sentiment_peak_key_includes_params(client, db_engine, db_org_id, monkeypatch):
    pid = _seed(db_engine, db_org_id)
    calls = _counting(monkeypatch, "sentiment_peak_context")
    wk = "2026-01-05"
    for _ in range(2):
        client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=negative")
    client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start={wk}&polarity=positive")
    assert calls["n"] == 2  # stessa combinazione cacheata; polarity diversa = chiave diversa
    # validazione formato resta PRIMA della cache
    assert client.get(f"/projects/{pid}/analytics/sentiment-peak?week_start=boh&polarity=negative").status_code == 422


def test_brand_ids_scan_runs_once(client, db_engine, db_org_id, monkeypatch):
    # Lo scan vive ora in brand_store (store materializzato, C-beta task 1):
    # assign_themes e' importato/chiamato li', non piu' in app.api.analytics.
    import app.metrics.brand_store as brand_store_mod
    pid = _seed(db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    cfg["tracked_brands"] = [{"name": "ADM", "keywords": ["adm"]}]
    assert client.put(f"/projects/{pid}/index-config", json={"config": cfg}).status_code == 200
    calls = _counting(monkeypatch, "assign_themes", mod=brand_store_mod)
    client.get(f"/projects/{pid}/analytics/overview?brand=ADM")
    client.get(f"/projects/{pid}/analytics/wordcloud?brand=ADM")
    client.get(f"/projects/{pid}/analytics/entities?brand=ADM")
    assert calls["n"] == 1  # un solo scan (self-heal) per brand/data_ver, condiviso tra endpoint
    assert client.get(f"/projects/{pid}/analytics/overview?brand=Ignoto").status_code == 422


def test_panel_cache_key_normalizes_brand():
    """'ADM' e ' adm ' sono lo stesso filtro → una sola entry di cache."""
    from app.api.analytics import _norm_brand
    assert _norm_brand("ADM") == "adm"
    assert _norm_brand("  adm  ") == "adm"
    assert _norm_brand(None) is None
    assert _norm_brand("") is None


def test_cross_org_404_unchanged(client, db_engine, db_org_id):
    from app.models import Organization
    S = sessionmaker(bind=db_engine)
    with S() as s:
        other = Organization(name="AltraOrg")
        s.add(other)
        s.flush()
        p = Project(name="Altrui", org_id=other.id)
        s.add(p)
        s.flush()
        opid = p.id
        s.commit()
    assert client.get(f"/projects/{opid}/analytics/summary").status_code == 404

"""Parita' metrics_daily == path live per overview/temporal(summary); fallback
per toggle/brand.

Task 3: sql_overview legge dallo store nel caso default (gate=True).
Task 4: temporal()/sql_summary legge dallo store nel caso default (gate=True).
Il test di parita' e' l'UNICO controllo cross-modulo che difende dal drift tra
le CASE copiate in daily_store._select_grouped e quelle vive in
sql_summary.temporal."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics import daily_store
from app.models import Mention, Project


def _force_live(monkeypatch):
    """Disabilita il ramo materializzato (gate->False) -> sql_overview usa il
    path live a PARITA' di filtri. Funziona perche' sql_overview importa
    `use_metrics_daily` LAZY dentro la funzione, quindi ne rilegge il valore
    patchato ad ogni chiamata."""
    monkeypatch.setattr(daily_store, "use_metrics_daily", lambda *a, **k: False)


def _both(client, monkeypatch, url):
    from app.metrics import graph_cache
    mat = client.get(url).json()
    graph_cache.panels.clear()
    graph_cache.clear()
    graph_cache.brand_ids.clear()  # <-- OBBLIGATORIO: altrimenti il 2o giro e' un cache-hit
    _force_live(monkeypatch)
    live = client.get(url).json()
    return mat, live


def _seed_project(db_engine, db_org_id) -> int:
    """Mention su piu' giorni/canali, sentiment misto (incl. NULL), una senza
    data (bucket day=NULL), una senza canale (channel=None), una spam, una
    duplicate."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="MetricsDailyOverview", org_id=db_org_id)
        s.add(p)
        s.flush()
        pid = p.id
        rows = [
            # (text, sentiment, channel, day|None, likes, comments, shares, reach, engagement, spam, dup)
            ("bello", 0.9, "tw", "2026-01-05", 3, 1, 0, 10, None, False, False),
            ("brutto", -0.9, "tw", "2026-01-05", 1, 0, 0, 5, None, False, False),
            ("boh", None, "tw", "2026-01-10", 2, 0, 1, 4, None, False, False),
            ("neutro ig", 0.1, "ig", "2026-01-06", 0, 0, 0, 7, 2.5, False, False),  # fallback engagement
            ("positivo ig", 0.5, "ig", "2026-01-06", 5, 2, 1, 20, None, False, False),
            ("senza data", 0.5, "tw", None, 1, 0, 0, 1, None, False, False),
            ("canale ignoto", 0.5, None, "2026-01-08", 2, 0, 0, 3, None, False, False),
            ("spam escluso", 0.9, "tw", "2026-01-05", 100, 0, 0, 100, None, True, False),
            ("duplicato escluso", -0.9, "ig", "2026-01-06", 50, 0, 0, 50, None, False, True),
        ]
        for i, (txt, sent, ch, day, likes, comments, shares, reach, eng, spam, dup) in enumerate(rows):
            pub = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) if day else None
            s.add(Mention(
                project_id=pid, text=txt, author_handle=f"@u{i}", url=f"http://x/{i}",
                sentiment=sent, channel=ch, published_at=pub,
                likes=likes, comments=comments, shares=shares, reach=reach, engagement=eng,
                spam=spam, is_duplicate=dup,
            ))
        s.commit()
    return pid


def test_overview_parity_default(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    mat, live = _both(client, monkeypatch, f"/projects/{pid}/analytics/overview")
    assert mat == live
    # sanity: spam/duplicate escluse dal totale (7 mention pulite su 9 seedate)
    assert mat["total_mentions"] == 7


def test_overview_parity_date_filter(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/overview?from=2026-01-05&to=2026-01-06"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    # bucket NULL e 01-10 esclusi dal filtro data -> restano 4 mention pulite
    assert mat["total_mentions"] == 4


def test_overview_parity_channel_filter(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/overview?channel=tw"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    # solo canale tw, bucket NULL-day incluso (nessun filtro data) -> 4 mention pulite tw
    # (0.9 pos, -0.9 neg, None unk, 0.5 pos)
    assert mat["total_mentions"] == 4
    assert mat["channel_breakdown"] == [{"channel": "tw", "volume": 4,
                                          "sentiment": {"pos": 2, "neu": 0, "neg": 1}}]


def test_overview_fallback_non_default_toggle(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/overview?exclude_spam=false"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    # la mention spam torna dentro -> 8 mention (7 pulite + 1 spam, duplicate resta escluso)
    assert mat["total_mentions"] == 8


def test_overview_fallback_brand(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config",
                    json={"config": {**cfg, "tracked_brands": [{"name": "Bello", "keywords": ["bello"]}]}})
    assert r.status_code == 200
    url = f"/projects/{pid}/analytics/overview?brand=Bello"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    assert mat["total_mentions"] == 1


def test_overview_uses_store_when_default(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    calls = {"n": 0}
    real = daily_store.load_daily_rows

    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(daily_store, "load_daily_rows", counting)

    r = client.get(f"/projects/{pid}/analytics/overview")
    assert r.status_code == 200
    assert calls["n"] == 1

    from app.metrics import graph_cache
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()

    r2 = client.get(f"/projects/{pid}/analytics/overview?exclude_spam=false")
    assert r2.status_code == 200
    assert calls["n"] == 1  # non gated -> load_daily_rows NON chiamata

    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config",
               json={"config": {**cfg, "tracked_brands": [{"name": "Bello", "keywords": ["bello"]}]}})

    r3 = client.get(f"/projects/{pid}/analytics/overview?brand=Bello")
    assert r3.status_code == 200
    assert calls["n"] == 1  # brand -> ids non None -> gated=False -> ancora nessuna nuova chiamata


# --- Task 4: temporal()/sql_summary ---------------------------------------
# lite=true evita include_theme_context/include_audience (temporal non ha
# bisogno di taxonomy; il gate riguarda SOLO il blocco temporale).

def test_summary_temporal_parity_default(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/summary?lite=true"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    # sanity: i blocchi temporali sono valorizzati (non liste vuote)
    assert mat["trend"]
    assert mat["weekly_trend"]
    assert mat["sentiment_over_time"]
    assert mat["weekly_interactions"]


def test_summary_temporal_parity_date_filter(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/summary?lite=true&from=2026-01-05&to=2026-01-06"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    assert mat["total_mentions"] == 4


def test_summary_temporal_parity_channel_filter(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/summary?lite=true&channel=tw"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    assert mat["total_mentions"] == 4


def test_summary_fallback_non_default_toggle(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    url = f"/projects/{pid}/analytics/summary?lite=true&exclude_spam=false"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    assert mat["total_mentions"] == 8


def test_summary_fallback_brand(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    r = client.put(f"/projects/{pid}/index-config",
                    json={"config": {**cfg, "tracked_brands": [{"name": "Bello", "keywords": ["bello"]}]}})
    assert r.status_code == 200
    url = f"/projects/{pid}/analytics/summary?lite=true&brand=Bello"
    mat, live = _both(client, monkeypatch, url)
    assert mat == live
    assert mat["total_mentions"] == 1


def test_summary_uses_store_when_default(client, db_engine, db_org_id, monkeypatch):
    pid = _seed_project(db_engine, db_org_id)
    calls = {"n": 0}
    real = daily_store.load_daily_rows

    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(daily_store, "load_daily_rows", counting)

    r = client.get(f"/projects/{pid}/analytics/summary?lite=true")
    assert r.status_code == 200
    assert calls["n"] == 1

    from app.metrics import graph_cache
    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()

    r2 = client.get(f"/projects/{pid}/analytics/summary?lite=true&exclude_spam=false")
    assert r2.status_code == 200
    assert calls["n"] == 1  # non gated -> load_daily_rows NON chiamata

    graph_cache.panels.clear(); graph_cache.clear(); graph_cache.brand_ids.clear()
    cfg = client.get(f"/projects/{pid}/index-config").json()["config"]
    client.put(f"/projects/{pid}/index-config",
               json={"config": {**cfg, "tracked_brands": [{"name": "Bello", "keywords": ["bello"]}]}})

    r3 = client.get(f"/projects/{pid}/analytics/summary?lite=true&brand=Bello")
    assert r3.status_code == 200
    assert calls["n"] == 1  # brand -> ids non None -> gated=False -> ancora nessuna nuova chiamata

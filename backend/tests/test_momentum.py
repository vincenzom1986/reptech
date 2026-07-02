from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.insights import momentum_kpis
from app.metrics.themes import theme_movers
from app.models import Project, Mention, Organization


def _row(sent, likes=0):
    return {"sentiment": sent, "likes": likes, "comments": 0, "shares": 0, "engagement": None}


# ---------------------------------------------------------------------------
# Pure tests: momentum_kpis
# ---------------------------------------------------------------------------

def test_momentum_kpis_deltas():
    cur = [_row(0.9), _row(0.9), _row(-0.9), _row(0.0)]   # 4 mentions, 2 pos, 1 neg
    prev = [_row(0.9), _row(-0.9)]                          # 2 mentions, 1 pos, 1 neg
    k = {d["key"]: d for d in momentum_kpis(cur, prev)}
    assert k["mentions"]["current"] == 4 and k["mentions"]["previous"] == 2
    assert k["mentions"]["delta"] == 100.0                  # (4-2)/2*100
    assert k["mentions"]["kind"] == "count"
    # % positivi: 50.0 ora vs 50.0 prima → 0 punti; % negativi 25.0 vs 50.0 → -25.0 punti
    assert k["positive_pct"]["kind"] == "share"
    assert k["positive_pct"]["delta"] == 0.0
    assert k["negative_pct"]["delta"] == -25.0


def test_momentum_kpis_no_prev():
    k = {d["key"]: d for d in momentum_kpis([_row(0.9)], None)}
    assert k["mentions"]["previous"] is None and k["mentions"]["delta"] is None


def test_momentum_kpis_prev_empty_window():
    # Finestra precedente VUOTA (nessun dato) → nessun confronto → previous/delta None per TUTTI
    # i KPI, incluse le quote (altrimenti % Positivi mostrerebbe un "+X pp" fuorviante vs 0%).
    k = {d["key"]: d for d in momentum_kpis([_row(0.9)], [])}
    for key in ("mentions", "interactions", "positive_pct", "negative_pct"):
        assert k[key]["previous"] is None, key
        assert k[key]["delta"] is None, key


def test_momentum_kpis_interactions_count_delta():
    """interactions (kind 'count') → ratio delta."""
    cur = [_row(0.0, likes=10), _row(0.0, likes=10)]   # 20 likes total
    prev = [_row(0.0, likes=5)]                          # 5 likes total
    k = {d["key"]: d for d in momentum_kpis(cur, prev)}
    assert k["interactions"]["kind"] == "count"
    assert k["interactions"]["current"] == 20
    assert k["interactions"]["previous"] == 5
    assert k["interactions"]["delta"] == 300.0           # (20-5)/5*100


def test_momentum_kpis_returns_four_kpis():
    """Always returns exactly 4 KPI entries with the expected keys."""
    k = momentum_kpis([_row(0.5)], None)
    assert len(k) == 4
    keys = {d["key"] for d in k}
    assert keys == {"mentions", "interactions", "positive_pct", "negative_pct"}


# ---------------------------------------------------------------------------
# Pure tests: theme_movers
# ---------------------------------------------------------------------------

def test_theme_movers_orders_and_filters():
    bd = {"themes": [
        {"id": "a", "name": "A", "volume": 100, "delta_volume_pct": 40, "sentiment_score": 0.2},
        {"id": "b", "name": "B", "volume": 50, "delta_volume_pct": -30, "sentiment_score": -0.1},
        {"id": "c", "name": "C", "volume": 10, "delta_volume_pct": None, "sentiment_score": None},
        {"id": "d", "name": "D", "volume": 80, "delta_volume_pct": 10, "sentiment_score": 0.0},
    ]}
    m = theme_movers(bd, top_n=5)
    assert [t["id"] for t in m["rising"]] == ["a", "d"]    # 40 desc, 10; None escluso
    assert [t["id"] for t in m["falling"]] == ["b"]         # -30
    assert m["rising"][0]["name"] == "A" and m["rising"][0]["volume"] == 100


def test_theme_movers_delta_zero_excluded():
    """Themes with delta_volume_pct == 0 go to neither rising nor falling."""
    bd = {"themes": [
        {"id": "x", "name": "X", "volume": 5, "delta_volume_pct": 0, "sentiment_score": 0.0},
    ]}
    m = theme_movers(bd)
    assert m["rising"] == [] and m["falling"] == []


def test_theme_movers_top_n_cap():
    """top_n limits rising/falling independently."""
    themes = [
        {"id": str(i), "name": str(i), "volume": i, "delta_volume_pct": i * 10, "sentiment_score": None}
        for i in range(1, 8)  # 7 rising themes
    ]
    bd = {"themes": themes}
    m = theme_movers(bd, top_n=3)
    assert len(m["rising"]) == 3
    assert len(m["falling"]) == 0


def test_theme_movers_view_keys():
    """Each mover carries id, name, volume, delta_volume_pct, sentiment_score."""
    bd = {"themes": [
        {"id": "z", "name": "Z", "volume": 20, "delta_volume_pct": 15, "sentiment_score": 0.5},
    ]}
    m = theme_movers(bd)
    item = m["rising"][0]
    assert set(item.keys()) == {"id", "name", "volume", "delta_volume_pct", "sentiment_score"}


# ---------------------------------------------------------------------------
# Endpoint tests
# ---------------------------------------------------------------------------

def _seed_two_windows(db_engine, org_id):
    """Seed a project with mentions across two windows (no taxonomy)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="MomTest", org_id=org_id)
        s.add(p)
        s.flush()
        # Current window: 3 mentions in Jan 2026
        for d, sent in [("2026-01-10", 0.9), ("2026-01-11", 0.9), ("2026-01-12", -0.5)]:
            s.add(Mention(
                project_id=p.id, text=f"post {d}", author_handle="@a",
                url=f"http://x/{d}", likes=5, comments=0, shares=0,
                sentiment=sent, channel="tw",
                published_at=datetime.fromisoformat(d).replace(tzinfo=timezone.utc),
            ))
        s.commit()
        return p.id


def test_momentum_endpoint_no_taxonomy(client, db_engine, db_org_id):
    """Project without taxonomy → kpis present, movers empty, needs_generation True."""
    pid = _seed_two_windows(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/momentum")
    assert r.status_code == 200
    body = r.json()
    assert body["needs_generation"] is True
    assert body["movers"] == {"rising": [], "falling": []}
    assert any(k["key"] == "mentions" for k in body["kpis"])
    # Should have 3 current mentions
    kmap = {k["key"]: k for k in body["kpis"]}
    assert kmap["mentions"]["current"] == 3


def test_momentum_endpoint_cross_org_404(client, db_engine, db_org_id):
    """Project in another org → 404 (not 403)."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        other_org = Organization(name="OtherOrg")
        s.add(other_org)
        s.flush()
        p = Project(name="OtherProj", org_id=other_org.id)
        s.add(p)
        s.flush()
        other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/momentum")
    assert r.status_code == 404

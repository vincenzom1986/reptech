from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.themes import interaction_peak
from app.models import Project, Mention, Organization


def test_interaction_peak_pure():
    rows = [
        {"text": "caffè buono", "author_handle": "@a", "url": "http://x/1", "likes": 100, "comments": 10, "shares": 5, "sentiment": 0.5},
        {"text": "colazione top", "author_handle": "@b", "url": "http://x/2", "likes": 3, "comments": 0, "shares": 0, "sentiment": 0.2},
    ]
    tax = [{"id": "colazione", "name": "Colazione", "keywords": ["colazione", "caffè"]}]
    r = interaction_peak(rows, tax, {"colazione": "Colazione"})
    assert r["likes"] == 103 and r["comments"] == 10 and r["shares"] == 5
    assert r["total"] == 118
    tp = r["top_post"]
    assert tp["author_handle"] == "@a" and tp["url"] == "http://x/1"
    assert tp["interactions"] == 115 and tp["share_pct"] == round(115 / 118 * 100, 1)
    assert r["theme"] == "Colazione"
    assert r["subtheme"] == "colazione"   # 1ª keyword che raggiunge il max conteggio (tie-break d'ordine)


def test_interaction_peak_empty():
    r = interaction_peak([], None, {})
    assert r["total"] == 0 and r["top_post"] is None and r["theme"] is None and r["subtheme"] is None and r["n_posts"] == 0


def test_interaction_peak_media_type_and_nposts():
    rows = [
        {"text": "foto colazione", "author_handle": "@a", "url": "http://x/1",
         "likes": 30, "comments": 10, "shares": 0, "engagement": None,
         "media_type": "CAROUSEL", "sentiment": 0.5},
        {"text": "un video", "author_handle": "@b", "url": None,
         "likes": 1, "comments": 0, "shares": 0, "engagement": None,
         "media_type": "VIDEO", "sentiment": 0.1},
    ]
    r = interaction_peak(rows, None, {})
    assert r["n_posts"] == 2
    assert r["top_post"]["media_type"] == "Carosello"   # CAROUSEL → Carosello (top_post è @a)


def test_interaction_peak_media_type_missing_and_empty_nposts():
    r = interaction_peak([], None, {})
    assert r["n_posts"] == 0 and r["top_post"] is None
    r2 = interaction_peak(
        [{"text": "x", "author_handle": "@a", "url": None, "likes": 1, "comments": 0,
          "shares": 0, "engagement": None, "media_type": None, "sentiment": 0.0}], None, {})
    assert r2["top_post"]["media_type"] == "(sconosciuto)" and r2["n_posts"] == 1


def test_interaction_peak_engagement_fallback():
    """Row con likes/comments/shares=None ma engagement>0: deve usare il fallback engagement.
    Il post engagement-only (50) batte il post con likes=3, vincendo come top_post."""
    rows = [
        {"text": "engagement only", "author_handle": "@eng", "url": "http://x/3",
         "likes": None, "comments": None, "shares": None, "engagement": 50.0, "sentiment": 0.1},
        {"text": "small likes", "author_handle": "@small", "url": "http://x/4",
         "likes": 3, "comments": 0, "shares": 0, "engagement": None, "sentiment": 0.0},
    ]
    r = interaction_peak(rows, None, {})
    # fallback: primo row usa engagement=50, secondo usa likes+comments+shares=3
    assert r["total"] == 53
    tp = r["top_post"]
    assert tp["author_handle"] == "@eng" and tp["url"] == "http://x/3"
    assert tp["interactions"] == 50


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IP", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="caffè buono", author_handle="@a", url="http://x/1",
                      likes=100, comments=10, shares=5, sentiment=0.5, channel="tw",
                      published_at=datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, text="colazione", author_handle="@b", url="http://x/2",
                      likes=3, sentiment=0.2, channel="tw",
                      published_at=datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_interaction_peak_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/interaction-peak", params={"week_start": "2026-01-05"})
    assert r.status_code == 200
    b = r.json()
    assert b["week_start"] == "2026-01-05"
    assert b["likes"] == 103 and b["total"] == 118
    assert b["top_post"]["author_handle"] == "@a" and b["top_post"]["url"] == "http://x/1"


def test_interaction_peak_bad_week_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/interaction-peak", params={"week_start": "nope"})
    assert r.status_code == 422


def test_interaction_peak_cross_org_404(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="X", org_id=o.id); s.add(p); s.flush(); other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/interaction-peak", params={"week_start": "2026-01-05"})
    assert r.status_code == 404

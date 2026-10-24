"""Drill-down degli indici: `GET /analytics/index-peak` mappa la data dell'estremo alla
settimana ISO e riusa il box "Picco" (peak_detail) del picco di interazioni."""
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Organization, Project


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IDX", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="servizio ottimo", author_handle="@pos", url="http://x/1",
                      likes=100, comments=10, shares=5, sentiment=0.8, channel="tw",
                      published_at=datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, text="servizio pessimo", author_handle="@neg", url="http://x/2",
                      likes=40, sentiment=-0.9, channel="tw",
                      published_at=datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, text="fuori settimana", author_handle="@old", url="http://x/3",
                      likes=999, sentiment=-0.9, channel="tw",
                      published_at=datetime(2025, 12, 30, 12, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_index_peak_visibility_maps_date_to_iso_week(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/index-peak",
                   params={"index": "visibility", "date": "2026-01-08", "driver": "reach"})
    assert r.status_code == 200
    b = r.json()
    assert b["week_start"] == "2026-01-05" and b["index"] == "visibility" and b["date"] == "2026-01-08"
    assert b["polarity"] is None
    assert b["top_post"]["author_handle"] == "@pos" and b["top_post"]["url"] == "http://x/1"
    assert b["n_posts"] == 2


def test_index_peak_matches_interaction_peak_for_same_week(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    a = client.get(f"/projects/{pid}/analytics/index-peak", params={"index": "visibility", "date": "2026-01-07"}).json()
    b = client.get(f"/projects/{pid}/analytics/interaction-peak", params={"week_start": "2026-01-05"}).json()
    assert a["top_post"] == b["top_post"]
    assert (a["theme"], a["subtheme"], a["n_posts"]) == (b["theme"], b["subtheme"], b["n_posts"])


def test_index_peak_reputational_negative_driver_filters_polarity(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/index-peak",
                   params={"index": "reputational", "date": "2026-01-07", "driver": "negative"})
    assert r.status_code == 200
    b = r.json()
    assert b["polarity"] == "negative"
    assert b["top_post"]["author_handle"] == "@neg"
    assert b["n_posts"] == 1


def test_index_peak_empty_week_has_no_post(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    b = client.get(f"/projects/{pid}/analytics/index-peak", params={"index": "visibility", "date": "2027-06-01"}).json()
    assert b["top_post"] is None and b["n_posts"] == 0


def test_index_peak_422_on_bad_params(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    assert client.get(f"/projects/{pid}/analytics/index-peak", params={"index": "nope", "date": "2026-01-07"}).status_code == 422
    assert client.get(f"/projects/{pid}/analytics/index-peak", params={"index": "visibility", "date": "07/01/2026"}).status_code == 422
    assert client.get(f"/projects/{pid}/analytics/index-peak",
                      params={"index": "visibility", "date": "2026-01-07", "driver": "magic"}).status_code == 422


def test_index_peak_cross_org_404(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="X", org_id=o.id); s.add(p); s.flush(); other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/index-peak", params={"index": "visibility", "date": "2026-01-07"})
    assert r.status_code == 404

from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        rows = [
            Mention(project_id=p.id, author_handle="@joe", text="love", channel="instagram",
                    sentiment=1.0, reach=100, engagement=5.0, likes=5, shares=2, author_followers=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@ann", text="hate", channel="x",
                    sentiment=-1.0, reach=50, engagement=2.0, likes=0, shares=0, author_followers=0,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, author_handle="@joe", text="meh", channel="instagram",
                    sentiment=0.0, reach=10, engagement=1.0, likes=1, shares=1, author_followers=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ]
        s.add_all(rows)
        s.commit()
        return p.id


def test_summary_aggregates(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert body["total_mentions"] == 3
    assert body["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert body["channel_breakdown"][0]["channel"] == "instagram"
    assert body["top_authors"][0]["author_handle"] == "@joe"


def test_summary_filters_by_channel_and_date(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    only_x = client.get(f"/projects/{pid}/analytics/summary?channel=x").json()
    assert only_x["total_mentions"] == 1
    may1 = client.get(f"/projects/{pid}/analytics/summary?from=2026-05-01&to=2026-05-01").json()
    assert may1["total_mentions"] == 2


def test_overview_returns_fast_first_paint_payload(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/overview").json()
    assert body["total_mentions"] == 3
    assert body["total_reach"] == 160
    assert body["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert body["channel_breakdown"][0]["channel"] == "instagram"
    assert "weekly_trend" not in body
    assert "peaks" not in body


def test_summary_includes_new_panels(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert "weekly_trend" in body
    assert "peaks" in body and isinstance(body["peaks"], list)
    assert "sentiment_over_time" in body
    assert "top_authors_enriched" in body
    # ordinamento per neg desc (come Brandwatch): @ann ha la mention negativa, @joe no
    assert body["top_authors_enriched"][0]["author_handle"] == "@ann"
    assert "mentions" in body["top_authors_enriched"][0]


def test_summary_lite_omits_audience_panels(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/summary?lite=true").json()
    assert body["total_mentions"] == 3
    assert body["channel_breakdown"]
    assert body["top_authors"] == []
    assert body["top_posts"] == []
    assert body["top_authors_enriched"] == []
    assert body["top_influencers"] == []
    assert body["domain_breakdown"] == []
    assert body["media_type_breakdown"] == []
    assert body["country_breakdown"] == {"items": [], "known": 0, "total": 0}
    assert body["gender_breakdown"] == {"items": [], "known": 0, "total": 0, "eligible": 0}


def test_audience_endpoint_returns_lazy_panels(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/audience").json()
    assert body["top_authors_enriched"][0]["author_handle"] == "@ann"
    assert body["top_influencers"]
    assert "domain_breakdown" in body
    assert "media_type_breakdown" in body
    assert body["country_breakdown"]["total"] == 3


def _seed_spike(db_engine, db_org_id):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="Spike", org_id=db_org_id)
        s.add(p); s.flush()
        rows = []
        # baseline: 5 settimane da 5 mention (mediana settimanale = 5)
        for wk in ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"]:
            for _ in range(5):
                rows.append(Mention(project_id=p.id, channel="x", sentiment=0.0,
                                    published_at=datetime.fromisoformat(f"{wk}T00:00:00+00:00")))
        # picco: 12 mention nella settimana del 2026-02-09 (12 = 2.4x mediana)
        for _ in range(12):
            rows.append(Mention(project_id=p.id, channel="news", sentiment=0.0,
                                published_at=datetime(2026, 2, 9, tzinfo=timezone.utc)))
        # coda: 5 mention
        for _ in range(5):
            rows.append(Mention(project_id=p.id, channel="x", sentiment=0.0,
                                published_at=datetime(2026, 2, 16, tzinfo=timezone.utc)))
        s.add_all(rows); s.commit()
        return p.id


def test_summary_peaks_respect_peak_sensitivity(client, db_engine, db_org_id):
    pid = _seed_spike(db_engine, db_org_id)
    # default (2.0): soglia = 2*mediana(5) = 10; picco 12 >= 10 -> 1 picco
    base = client.get(f"/projects/{pid}/analytics/summary").json()
    assert len(base["peaks"]) == 1
    # sensibilità Bassa (k=3.0): soglia = 15; picco 12 < 15 -> nessun picco
    client.put(f"/projects/{pid}/index-config", json={"config": {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "use_engagement_fallback": True, "authority_weighting": True, "peak_sensitivity": 3.0,
    }})
    hi = client.get(f"/projects/{pid}/analytics/summary").json()
    assert hi["peaks"] == []

from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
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


def test_summary_aggregates(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert body["total_mentions"] == 3
    assert body["sentiment_breakdown"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}
    assert body["channel_breakdown"][0]["channel"] == "instagram"
    assert body["top_authors"][0]["author_handle"] == "@joe"


def test_summary_filters_by_channel_and_date(client, db_engine):
    pid = _seed(db_engine)
    only_x = client.get(f"/projects/{pid}/analytics/summary?channel=x").json()
    assert only_x["total_mentions"] == 1
    may1 = client.get(f"/projects/{pid}/analytics/summary?from=2026-05-01&to=2026-05-01").json()
    assert may1["total_mentions"] == 2


def test_summary_includes_new_panels(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    assert "weekly_trend" in body
    assert "peaks" in body and isinstance(body["peaks"], list)
    assert "sentiment_over_time" in body
    assert "top_authors_enriched" in body
    # ordinamento per neg desc (come Brandwatch): @ann ha la mention negativa, @joe no
    assert body["top_authors_enriched"][0]["author_handle"] == "@ann"
    assert "mentions" in body["top_authors_enriched"][0]

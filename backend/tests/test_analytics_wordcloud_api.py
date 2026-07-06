from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id)
        s.add(p)
        s.flush()
        s.add_all([
            Mention(project_id=p.id, text="prodotto bellissimo prodotto", sentiment=1.0,
                    channel="instagram", published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="prodotto pessimo", sentiment=-1.0,
                    channel="x", published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_wordcloud_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/wordcloud").json()
    terms = {t["term"]: t for t in body["terms"]}
    assert terms["prodotto"]["count"] == 3


def test_wordcloud_respects_channel_filter(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/wordcloud?channel=x").json()
    terms = {t["term"]: t for t in body["terms"]}
    assert terms["prodotto"]["count"] == 1


def test_wordcloud_endpoint_fetches_only_needed_columns(client, monkeypatch):
    from app.api import analytics

    pid = client.post("/projects", json={"name": "P"}).json()["id"]
    captured = {}

    def fake_fetch_rows(db, project_id, frm, to, channel, exclude_spam=True,
                        exclude_duplicates=True, columns=(), ids=None):
        captured["columns"] = columns
        return [{"text": "prodotto buono", "sentiment": 1.0}]

    monkeypatch.setattr(analytics, "_fetch_rows", fake_fetch_rows)

    body = client.get(f"/projects/{pid}/analytics/wordcloud").json()

    assert captured["columns"] == ("text", "sentiment")
    assert body["terms"]

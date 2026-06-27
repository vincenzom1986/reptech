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

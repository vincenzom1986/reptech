from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def test_summary_includes_conversation_types(client, db_engine, db_org_id):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, text="a", sentiment=1.0, post_type="post",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="b", sentiment=-1.0, post_type="reply",
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
        ])
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/summary").json()
    types = {t["post_type"]: t for t in body["conversation_types"]}
    assert types["post"]["volume"] == 1
    assert types["reply"]["volume"] == 1

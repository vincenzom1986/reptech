from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="@joe", text="love", channel="x",
                      sentiment=1.0, reach=100, published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_post_then_get_insight(client, db_engine):
    pid = _seed(db_engine)
    gen = client.post(f"/projects/{pid}/insight")
    assert gen.status_code == 200
    assert gen.json()["content"]["summary"] == "fake"
    got = client.get(f"/projects/{pid}/insight")
    assert got.json()["content"]["summary"] == "fake"


def test_get_insight_none_when_absent(client):
    p = client.post("/projects", json={"name": "Empty"}).json()
    assert client.get(f"/projects/{p['id']}/insight").json() is None


def test_post_insight_empty_project_has_caveat(client):
    p = client.post("/projects", json={"name": "NoData"}).json()
    body = client.post(f"/projects/{p['id']}/insight").json()
    assert body["content"]["caveats"]

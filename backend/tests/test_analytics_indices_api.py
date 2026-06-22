from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project


def _seed_balanced(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P")
        s.add(p)
        s.flush()
        s.add_all([
            Mention(project_id=p.id, sentiment=1.0, reach=10,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, sentiment=-1.0, reach=10,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_indices_balanced_reputational_zero(client, db_engine):
    pid = _seed_balanced(db_engine)
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["insufficient_data"] is False
    assert body["reputational_impact"]["value"] == 0.0
    assert body["reputational_impact"]["coverage"] == 1.0
    assert "value" in body["visibility"]


def test_indices_empty_project(client):
    project = client.post("/projects", json={"name": "Empty"}).json()
    body = client.get(f"/projects/{project['id']}/analytics/indices").json()
    assert body["insufficient_data"] is True


def test_indices_uses_updated_config(client, db_engine):
    pid = _seed_balanced(db_engine)
    # disattiva authority + engagement fallback: il bilanciamento resta 0, ma la chiamata deve restare valida
    new = {"visibility_weights": {"reach": 1.0, "volume": 0.0, "audience": 0.0, "amplification": 0.0},
           "use_engagement_fallback": False, "authority_weighting": False}
    client.put(f"/projects/{pid}/index-config", json={"config": new})
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["reputational_impact"]["value"] == 0.0

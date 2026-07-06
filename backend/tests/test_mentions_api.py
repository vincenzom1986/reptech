from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Dataset, Mention, Project


def _ingest_two(client, db_engine):
    project_resp = client.post("/projects", json={"name": "Brand X"})
    project_id = project_resp.json()["id"]

    # Insert mentions directly via DB (M1 ingest/csv removed in M2)
    TestingSessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    db = TestingSessionLocal()
    try:
        dataset = Dataset(project_id=project_id, filename="e.csv")
        db.add(dataset)
        db.flush()
        db.add(Mention(project_id=project_id, dataset_id=dataset.id,
                       author_handle="@joe", text="love it", likes=5,
                       raw={"Author": "@joe", "Message": "love it", "Likes": "5"}))
        db.add(Mention(project_id=project_id, dataset_id=dataset.id,
                       author_handle="@ann", text="hate it", likes=0,
                       raw={"Author": "@ann", "Message": "hate it", "Likes": "0"}))
        db.commit()
    finally:
        db.close()

    return project_id


def test_list_mentions_with_pagination(client, db_engine):
    project_id = _ingest_two(client, db_engine)

    all_rows = client.get(f"/projects/{project_id}/mentions")
    assert all_rows.status_code == 200
    assert len(all_rows.json()) == 2
    assert all_rows.headers["X-Total-Count"] == "2"

    first = client.get(f"/projects/{project_id}/mentions?limit=1&offset=0")
    second = client.get(f"/projects/{project_id}/mentions?limit=1&offset=1")
    assert len(first.json()) == 1
    assert len(second.json()) == 1
    assert first.json()[0]["id"] != second.json()[0]["id"]
    assert first.headers["X-Total-Count"] == "2"

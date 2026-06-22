import io
import json


def _ingest_two(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv_bytes = (
        "Author,Message,Likes\n@joe,love it,5\n@ann,hate it,0\n"
    ).encode("utf-8")
    mapping = {"Author": "author_handle", "Message": "text", "Likes": "likes"}
    client.post(
        f"/projects/{project['id']}/ingest/csv",
        files={"file": ("e.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"mapping": json.dumps(mapping)},
    )
    return project["id"]


def test_list_mentions_with_pagination(client):
    project_id = _ingest_two(client)

    all_rows = client.get(f"/projects/{project_id}/mentions")
    assert all_rows.status_code == 200
    assert len(all_rows.json()) == 2

    first = client.get(f"/projects/{project_id}/mentions?limit=1&offset=0")
    second = client.get(f"/projects/{project_id}/mentions?limit=1&offset=1")
    assert len(first.json()) == 1
    assert len(second.json()) == 1
    assert first.json()[0]["id"] != second.json()[0]["id"]

import io
import json


def test_ingest_csv_creates_mentions(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()

    csv_bytes = (
        "Author,Message,Sentiment,Likes,Date\n"
        "@joe,love it,positive,5,2026-05-01\n"
        "@ann,hate it,negative,0,2026-05-02\n"
    ).encode("utf-8")

    mapping = {
        "Author": "author_handle",
        "Message": "text",
        "Sentiment": "sentiment",
        "Likes": "likes",
        "Date": "published_at",
    }

    resp = client.post(
        f"/projects/{project['id']}/ingest/csv",
        files={"file": ("export.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"mapping": json.dumps(mapping)},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["rows_total"] == 2
    assert body["rows_ok"] == 2
    assert body["rows_skipped"] == 0
    assert body["dataset_id"] > 0

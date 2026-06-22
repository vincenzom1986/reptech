import io


def _preview(client, project_id, name, content):
    return client.post(
        f"/projects/{project_id}/ingest/preview",
        files={"files": (name, io.BytesIO(content), "text/csv")},
    ).json()


def test_confirm_writes_mentions_and_saves_template(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv = b"Author,Message,Sentiment,Likes,Date\n@joe,love it,positive,5,2026-05-01\n@ann,hate it,negative,0,2026-05-02\n"
    preview = _preview(client, project["id"], "export.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}

    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": "Brandwatch"}]},
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["status"] == "done"
    assert result["rows_ok"] == 2

    mentions = client.get(f"/projects/{project['id']}/mentions").json()
    assert {m["author_handle"] for m in mentions} == {"@joe", "@ann"}

    # Secondo upload con stesso fingerprint → mapping proposto da template
    preview2 = _preview(client, project["id"], "export.csv", csv)
    sources = {c["source"] for c in preview2["files"][0]["proposed_mapping"] if c["canonical_field"]}
    assert "template" in sources


def test_confirm_skips_aggregate_file(client):
    project = client.post("/projects", json={"name": "Agg"}).json()
    csv = b"Date,Volume,Reach,Share of Voice\n2026-05-01,100,9000,0.3\n"
    preview = _preview(client, project["id"], "daily.csv", csv)
    fp = preview["files"][0]
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": {}}]},
    )
    assert resp.json()["results"][0]["status"] == "skipped"


def test_confirm_dedups_against_existing(client):
    project = client.post("/projects", json={"name": "Dedup"}).json()
    csv = b"ExtId,Message\nX1,hello\nX1,dup\n"
    preview = _preview(client, project["id"], "d.csv", csv)
    fp = preview["files"][0]
    mapping = {"ExtId": "external_id", "Message": "text"}
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping}]},
    )
    result = resp.json()["results"][0]
    assert result["rows_ok"] == 1
    assert result["rows_skipped"] == 1

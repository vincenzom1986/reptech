import io


def test_preview_returns_proposed_mapping(client):
    project = client.post("/projects", json={"name": "Brand X"}).json()
    csv_bytes = b"Author,Message,Likes,Date\n@joe,love it,5,2026-05-01\n"
    resp = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("export.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["upload_id"]
    assert len(body["files"]) == 1
    fp = body["files"][0]
    assert fp["granularity"] == "mention"
    assert fp["will_skip"] is False
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"]}
    assert mapping["Author"] == "author_handle"
    assert mapping["Message"] == "text"
    assert fp["dataset_id"] > 0


def test_preview_flags_aggregate_file_as_skip(client):
    project = client.post("/projects", json={"name": "Agg"}).json()
    csv_bytes = b"Date,Volume,Reach,Share of Voice\n2026-05-01,100,9000,0.3\n"
    resp = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("daily.csv", io.BytesIO(csv_bytes), "text/csv")},
    )
    fp = resp.json()["files"][0]
    assert fp["granularity"] == "aggregate"
    assert fp["will_skip"] is True


def test_preview_surfaces_extract_warnings(client):
    # xlsx reale salvato con estensione .csv -> il preview deve mostrare il warning sniffing
    from openpyxl import Workbook

    project = client.post("/projects", json={"name": "Sniff"}).json()
    wb = Workbook()
    ws = wb.active
    ws.append(["Author", "Message"])
    ws.append(["@joe", "hi"])
    buf = io.BytesIO()
    wb.save(buf)
    resp = client.post(
        f"/projects/{project['id']}/ingest/preview",
        files={"files": ("mentions.csv", buf.getvalue(), "text/csv")},
    )
    assert resp.status_code == 200
    fp = resp.json()["files"][0]
    assert fp["file_format"] == "xlsx"
    assert any("contenuto Excel" in w for w in fp["warnings"])

import io
import os

from sqlalchemy.orm import sessionmaker

from app.models import Dataset


def _preview(client, project_id, name, content):
    return client.post(
        f"/projects/{project_id}/ingest/preview",
        files={"files": (name, io.BytesIO(content), "text/csv")},
    ).json()


def _preview_multi(client, project_id, files):
    """Preview multiple files in one multipart request."""
    return client.post(
        f"/projects/{project_id}/ingest/preview",
        files=[("files", (name, io.BytesIO(content), "text/csv")) for name, content in files],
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


def test_confirm_dedups_across_files_in_one_upload(client):
    """Cross-file dedup: two files in the same upload sharing an external_id must yield one mention."""
    project = client.post("/projects", json={"name": "CrossDedup"}).json()
    project_id = project["id"]
    mapping = {"ExtId": "external_id", "Message": "text"}

    # File A: X1 only
    csv_a = b"ExtId,Message\nX1,hello\n"
    # File B: X1 (duplicate of A) + Y2 (new)
    csv_b = b"ExtId,Message\nX1,again\nY2,new\n"

    preview = _preview_multi(client, project_id, [("a.csv", csv_a), ("b.csv", csv_b)])
    upload_id = preview["upload_id"]
    files_payload = [
        {"dataset_id": fp["dataset_id"], "mapping": mapping}
        for fp in preview["files"]
    ]

    resp = client.post(
        f"/projects/{project_id}/ingest/confirm",
        json={"upload_id": upload_id, "files": files_payload},
    )
    assert resp.status_code == 200

    mentions = client.get(f"/projects/{project_id}/mentions").json()
    # X1 must appear once (deduplicated across files), Y2 must appear once
    texts = [m["text"] for m in mentions]
    assert len(mentions) == 2, f"Expected 2 mentions (X1 deduped), got {len(mentions)}: {texts}"
    assert "hello" in texts, "X1 from file A must be present"
    assert "new" in texts, "Y2 from file B must be present"


def test_confirm_failed_file_when_staging_missing(client, db_engine):
    """Confirm returns status=failed (not 500) when the staged file has been removed."""
    project = client.post("/projects", json={"name": "FailStage"}).json()
    csv = b"Author,Message\n@joe,hello\n"
    preview = _preview(client, project["id"], "gone.csv", csv)
    fp = preview["files"][0]
    dataset_id = fp["dataset_id"]

    # Read the staging_path from the DB and delete the file before confirm
    TestingSessionLocal = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    db = TestingSessionLocal()
    try:
        ds = db.get(Dataset, dataset_id)
        staging_path = ds.staging_path
    finally:
        db.close()

    if staging_path:
        os.remove(staging_path)

    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={
            "upload_id": preview["upload_id"],
            "files": [{"dataset_id": dataset_id, "mapping": {"Author": "author_handle", "Message": "text"}}],
        },
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["status"] == "failed"


def test_confirm_bulk_inserts_over_1000_rows(client):
    # >1000 righe -> esercita il multi-batch; conteggi e dati identici al percorso storico
    project = client.post("/projects", json={"name": "Bulk"}).json()
    body = "\n".join(f"@u{i},testo numero {i},2026-05-01" for i in range(1200))
    csv = ("Author,Message,Date\n" + body + "\n").encode()
    preview = _preview(client, project["id"], "big.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": None}]},
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["rows_ok"] == 1200
    assert result["rows_skipped"] == 0
    # spot-check dati reali in DB (il GET /mentions e' paginato a 500 max)
    page = client.get(f"/projects/{project['id']}/mentions?limit=5").json()
    assert len(page) == 5
    assert all(m["text"].startswith("testo numero") for m in page)


def test_confirm_marks_near_duplicates_and_stores_key(client, db_engine):
    project = client.post("/projects", json={"name": "NearDup"}).json()
    pid = project["id"]
    # 6 righe identiche (stesso autore+testo, niente ext/url → non deduplicate all'ingest)
    body = "".join("@promo,compra ora,positive,0,2026-05-01\n" for _ in range(6))
    csv = ("Author,Message,Sentiment,Likes,Date\n" + body).encode()
    preview = _preview(client, pid, "e.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    resp = client.post(
        f"/projects/{pid}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": "BW"}]},
    )
    assert resp.status_code == 200
    assert resp.json()["results"][0]["rows_ok"] == 6

    from app.models import Mention
    s = sessionmaker(bind=db_engine)()
    ms = s.query(Mention).filter(Mention.project_id == pid).all()
    s.close()
    assert len(ms) == 6
    assert all(m.dup_cluster_key for m in ms)          # chiave materializzata all'insert
    assert sum(1 for m in ms if m.is_duplicate) == 5   # cluster di 6 → 5 duplicate (tieni la prima)


def test_delete_dataset_self_heals_stale_duplicates(client, db_engine):
    """Regressione: cancellare un dataset che faceva scendere un cluster near-dup sotto la
    soglia (min_cluster=5) deve de-marcare is_duplicate sulle righe rimaste, non lasciarle
    stantie per sempre (il recompute incrementale al confirm e' solo additivo)."""
    project = client.post("/projects", json={"name": "DeleteHeal"}).json()
    pid = project["id"]

    # D1: 3 righe identiche (stesso autore+testo, niente ext/url)
    body1 = "".join("@promo,compra ora,positive,0,2026-05-01\n" for _ in range(3))
    csv1 = ("Author,Message,Sentiment,Likes,Date\n" + body1).encode()
    preview1 = _preview(client, pid, "d1.csv", csv1)
    fp1 = preview1["files"][0]
    mapping1 = {c["column"]: c["canonical_field"] for c in fp1["proposed_mapping"] if c["canonical_field"]}
    resp1 = client.post(
        f"/projects/{pid}/ingest/confirm",
        json={"upload_id": preview1["upload_id"],
              "files": [{"dataset_id": fp1["dataset_id"], "mapping": mapping1, "source_tool": "BW"}]},
    )
    assert resp1.status_code == 200
    assert resp1.json()["results"][0]["rows_ok"] == 3

    # D2: 2 righe identiche allo stesso contenuto → cluster totale di 5
    body2 = "".join("@promo,compra ora,positive,0,2026-05-01\n" for _ in range(2))
    csv2 = ("Author,Message,Sentiment,Likes,Date\n" + body2).encode()
    preview2 = _preview(client, pid, "d2.csv", csv2)
    fp2 = preview2["files"][0]
    mapping2 = {c["column"]: c["canonical_field"] for c in fp2["proposed_mapping"] if c["canonical_field"]}
    resp2 = client.post(
        f"/projects/{pid}/ingest/confirm",
        json={"upload_id": preview2["upload_id"],
              "files": [{"dataset_id": fp2["dataset_id"], "mapping": mapping2, "source_tool": "BW"}]},
    )
    assert resp2.status_code == 200
    result2 = resp2.json()["results"][0]
    assert result2["rows_ok"] == 2
    d2_id = result2["dataset_id"]

    from app.models import Mention
    TestingSessionLocal = sessionmaker(bind=db_engine)
    s = TestingSessionLocal()
    ms = s.query(Mention).filter(Mention.project_id == pid).all()
    s.close()
    assert len(ms) == 5
    assert sum(1 for m in ms if m.is_duplicate) == 4   # cluster di 5 → 4 duplicate (tieni la prima)

    # Cancella D2: il cluster totale scende a 3 (< min_cluster=5)
    del_resp = client.delete(f"/projects/{pid}/datasets/{d2_id}")
    assert del_resp.status_code == 204

    s = TestingSessionLocal()
    ms_after = s.query(Mention).filter(Mention.project_id == pid).all()
    s.close()
    assert len(ms_after) == 3
    # Self-heal atteso: nessuna riga deve restare marcata is_duplicate=True
    assert sum(1 for m in ms_after if m.is_duplicate) == 0

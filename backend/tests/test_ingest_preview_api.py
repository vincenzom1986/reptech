import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor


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


def test_preview_keeps_order_and_isolates_broken_file(client):
    # 3 file: il secondo e' un .xlsx corrotto -> deve fallire DA SOLO,
    # gli altri due restano ok e l'ordine dell'output e' quello di upload.
    project = client.post("/projects", json={"name": "Par"}).json()
    files = [
        ("files", ("a.csv", io.BytesIO(b"Author,Message\n@a,ciao\n"), "text/csv")),
        ("files", ("b.xlsx", io.BytesIO(b"PK\x03\x04garbage-non-xlsx"), "application/octet-stream")),
        ("files", ("c.csv", io.BytesIO(b"Author,Message\n@b,hola\n"), "text/csv")),
    ]
    r = client.post(f"/projects/{project['id']}/ingest/preview", files=files)
    assert r.status_code == 200
    out = r.json()["files"]
    assert [f["filename"] for f in out] == ["a.csv", "b.xlsx", "c.csv"]
    assert out[0]["will_skip"] is False and out[2]["will_skip"] is False
    assert out[1]["will_skip"] is True
    assert any("Lettura fallita" in w for w in out[1]["warnings"])


def _extracted(name: str):
    from app.ingest.extract import ExtractedFile

    return ExtractedFile(filename=name, file_format="csv", encoding="utf-8",
                         delimiter=",", staging_path=f"/staging/{name}")


def test_preview_parsing_is_capped_process_wide(monkeypatch):
    """Il tetto al parsing e' del PROCESSO, non della richiesta.

    Il pool e' creato per-richiesta: K preview concorrenti = K x _PREVIEW_WORKERS
    frame Polars parsati insieme (RAM Kx e GIL conteso). Qui simuliamo 4 richieste
    concorrenti e misuriamo i parsing DAVVERO simultanei dentro il worker."""
    import polars as pl
    from app.api import ingest

    live = 0
    peak = 0
    lock = threading.Lock()

    def fake_read_dataframe(ef):
        nonlocal live, peak
        with lock:
            live += 1
            peak = max(peak, live)
        time.sleep(0.05)  # finestra in cui i parsing concorrenti si sovrappongono
        with lock:
            live -= 1
        return pl.DataFrame({"Author": ["@a"], "Message": ["ciao"]})

    monkeypatch.setattr(ingest, "read_dataframe", fake_read_dataframe)

    files = [_extracted(f"f{i}.csv") for i in range(3)]
    n_requests = 4

    def one_request() -> list[dict]:
        # esattamente cio' che fa ingest_preview: un pool suo per ogni richiesta
        with ThreadPoolExecutor(max_workers=ingest._PREVIEW_WORKERS) as pool:
            return list(pool.map(ingest._parse_preview_file, files))

    with ThreadPoolExecutor(max_workers=n_requests) as reqs:
        futures = [reqs.submit(one_request) for _ in range(n_requests)]
        results = [r for f in futures for r in f.result()]

    assert len(results) == n_requests * len(files)
    assert all(r["granularity"] == "mention" for r in results)  # parse riuscito
    assert peak > 1, "il parsing non e' piu' parallelo: il semaforo e' troppo stretto"
    # senza semaforo di modulo: 4 richieste x 3 worker = 12 parsing simultanei
    assert peak <= ingest._PREVIEW_WORKERS, f"parsing simultanei nel processo: {peak}"


def test_preview_semaphore_is_released_on_parse_error(monkeypatch):
    """File rotto: il permesso deve tornare al semaforo (il worker cattura
    l'eccezione e ritorna) — altrimenti dopo N file illeggibili la preview si
    inchioda per sempre."""
    from app.api import ingest

    def boom(ef):
        raise ValueError("file rotto")

    monkeypatch.setattr(ingest, "read_dataframe", boom)

    for i in range(ingest._PREVIEW_WORKERS + 2):
        assert "error" in ingest._parse_preview_file(_extracted(f"rotto{i}.csv"))

    taken = [ingest._PREVIEW_SEMAPHORE.acquire(blocking=False)
             for _ in range(ingest._PREVIEW_WORKERS)]
    try:
        assert all(taken), "permessi persi: il semaforo non e' rilasciato sull'errore"
    finally:
        for ok in taken:
            if ok:
                ingest._PREVIEW_SEMAPHORE.release()

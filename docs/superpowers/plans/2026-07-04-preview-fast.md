# Preview veloce (solo-calamine + parse parallelo) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Il preview dei file smette di pagare il peek openpyxl (1,9s/file reali + GIL bloccato) e parsa i file di un batch in parallelo: 10×22MB da 164s a ~30-40s, server reattivo durante gli upload.

**Architecture:** (A) Il ramo xlsx di `read_dataframe` diventa solo-calamine: l'indice del preambolo si calcola sulla stessa lettura `has_header=False` da cui poi si taglia (unica semantica righe by construction; spariscono peek, fallback stylesheet e worksheets[0]). (B) In `ingest_preview` la parte PURA per-file (parse+classify+fingerprint) va in un `ThreadPoolExecutor` cap 3 con ordine preservato; la fase DB resta sequenziale e identica.

**Tech Stack:** polars/calamine, concurrent.futures (stdlib — nessuna dipendenza nuova), FastAPI.

## Global Constraints
- NESSUNA migrazione/dipendenza. Confirm INVARIATO. Determinismo: risultati del preview nell'ORDINE originale dei file.
- `_PREVIEW_WORKERS = 3` (memoria bounded: il DataFrame muore dentro il worker; container 4GB).
- Warning preambolo INVARIATO: `f"Rilevato preambolo: saltate {h} righe di intestazione"`. Percorso h==0 = `pl.read_excel(path)` normale (nomi header byte-identici a oggi).
- I 2 test monkeypatch del peek (`test_read_excel_peek_failure_falls_back_to_calamine`, `test_read_excel_peek_failure_normal_file_still_reads`) vengono RIMOSSI (code-path eliminato); TUTTI gli altri test extract restano INVARIATI e verdi (blank-row, multi-sheet, preamble xlsx/csv, csv-travestito, BadZipFile, no-preamble, `_make_xlsx_grid`/`_BW_XLSX_ROWS` restano: usati da altri test).
- **SMOKE POSTGRES OBBLIGATORIO** in Task 2 (`tests/test_ingest_preview_api.py tests/test_extract.py` su :5544, driver `postgresql+psycopg://` v3, readiness `pg_isready` in loop).
- Commit con due `-m`, MAI printf con `\"`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ingest/extract.py` — riscrittura ramo xlsx di `read_dataframe` (:137-200) + rimozione `from openpyxl import load_workbook` (:11).
- `backend/tests/test_extract.py` — rimozione dei 2 test monkeypatch.
- `backend/app/api/ingest.py` — `_PREVIEW_WORKERS`, worker puro `_parse_preview_file`, split fase-1-parallela / fase-2-sequenziale in `ingest_preview` (:54-113).
- `backend/tests/test_ingest_preview_api.py` — 1 test nuovo (ordine + isolamento file corrotto).

---

### Task 1: Extract solo-calamine

**Files:**
- Modify: `backend/app/ingest/extract.py:11` (import) e `:137-200` (ramo xlsx)
- Test: `backend/tests/test_extract.py` (rimozione 2 test)

**Interfaces:**
- Consumes: `_header_row_index(counts) -> int`, `_clean_header_names(cells) -> list[str]` (esistenti, invariati).
- Produces: `read_dataframe(ef)` con lo stesso contratto osservabile (stesse colonne/righe/warning per tutti i casi coperti dai test superstiti), senza openpyxl.

- [ ] **Step 1: Rimuovi i 2 test obsoleti**

In `backend/tests/test_extract.py` elimina INTERAMENTE le due funzioni `test_read_excel_peek_failure_falls_back_to_calamine` e `test_read_excel_peek_failure_normal_file_still_reads` (monkeypatchano `extract_mod.load_workbook`, che sta per sparire). NON toccare nient'altro nel file (in particolare `_make_xlsx_grid`, `_BW_XLSX_ROWS`, il test multi-foglio e quello blank-row).

- [ ] **Step 2: Riscrivi il ramo xlsx**

In `backend/app/ingest/extract.py`: rimuovi `from openpyxl import load_workbook` (riga 11) e sostituisci l'INTERO blocco `if ef.file_format == "xlsx":` (righe 137-200, commenti inclusi) con:

```python
    if ef.file_format == "xlsx":
        # SOLO calamine: l'indice del preambolo si calcola sullo STESSO frame
        # (`raw`) da cui poi si taglia -> unica semantica righe per costruzione.
        # (Il vecchio peek openpyxl era lento sui file reali - sharedStrings
        # caricate per intero anche in read_only, GIL bloccato durante gli
        # upload - e crashava sugli stylesheet Brandwatch; calamine legge
        # quei file nativamente e rilascia il GIL.)
        raw = pl.read_excel(ef.staging_path, has_header=False)
        n = min(20, raw.height)
        counts = [
            sum(1 for c in row if c is not None and str(c).strip())
            for row in raw.head(n).rows()
        ]
        h = _header_row_index(counts)
        if h == 0:
            df = pl.read_excel(ef.staging_path)  # percorso normale: nomi header byte-identici a oggi
        else:
            df = raw.slice(h + 1)
            df.columns = _clean_header_names(list(raw.row(h)))
            ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
        return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
```

- [ ] **Step 3: Run extract tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_extract.py -o addopts="" -q`
Expected: PASS (20 test, i 22 di prima meno i 2 rimossi) — blank-row, multi-sheet, preamboli, csv-travestito, BadZipFile tutti verdi SENZA modifiche.

- [ ] **Step 4: Full suite**

Run: `cd backend && .venv/bin/python -m pytest -o addopts="" -q`
Expected: PASS (459 = 461 − 2 rimossi). Verifica anche: `grep -rn "load_workbook\|openpyxl" backend/app/` → NESSUN risultato in `app/` (openpyxl resta solo in `app/exports/excel.py` per gli export e nei test come builder — se `excel.py` compare nel grep è OK, è un altro modulo).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/extract.py backend/tests/test_extract.py
git commit -m 'perf(ingest): lettura xlsx solo-calamine (via il peek openpyxl lento sui file reali)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: Preview parallelo (cap 3)

**Files:**
- Modify: `backend/app/api/ingest.py` (import, costante, worker, `ingest_preview` :54-113)
- Test: `backend/tests/test_ingest_preview_api.py` (append)

**Interfaces:**
- Consumes: `read_dataframe(ef)` (Task 1), `classify(headers, sample_rows)`, `compute_fingerprint(headers)` (esistenti, puri).
- Produces: `_parse_preview_file(ef: ExtractedFile) -> dict` (chiavi: `headers, sample_rows, granularity, reason, fingerprint` oppure `error`); `ingest_preview` con output byte-identico a oggi.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_ingest_preview_api.py` (il file ha già `io` importato e gli helper `_preview`/`_preview_multi` — riusa il pattern multipart del file; se `_preview_multi` accetta una lista (nome, bytes, mime) usala, altrimenti la forma esplicita qui sotto):

```python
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
```

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_preview_api.py::test_preview_keeps_order_and_isolates_broken_file -o addopts="" -q`
Expected: PASS già col codice attuale (è la guardia di equivalenza: ordine e isolamento esistono già in sequenziale). Serve a PINNARE il comportamento prima di parallelizzare.

- [ ] **Step 2: Implement**

In `backend/app/api/ingest.py`:

(a) Import in cima (con gli altri): `from concurrent.futures import ThreadPoolExecutor`. Costante accanto a `_INSERT_BATCH`:
```python
# Parse del preview in parallelo: calamine (Rust) rilascia il GIL -> i file di
# un batch si parsano davvero in parallelo. Cap conservativo: la memoria di
# picco e' ~N DataFrame simultanei e il container ha 4GB.
_PREVIEW_WORKERS = 3
```

(b) Worker puro (sopra `ingest_preview`):
```python
def _parse_preview_file(ef: ExtractedFile) -> dict:
    """Fase PURA del preview (niente db): parse + classificazione + fingerprint.

    Il DataFrame muore qui dentro: tornano solo dati piccoli, cosi' la memoria
    di picco resta bounded dai worker e non dalla dimensione del batch."""
    try:
        df = read_dataframe(ef)
    except Exception as exc:  # noqa: BLE001 - file rotto: non bloccare gli altri
        return {"error": str(exc)}
    headers = df.columns
    sample_rows = df.head(5).to_dicts()
    granularity, reason = classify(headers, sample_rows)
    return {
        "headers": headers, "sample_rows": sample_rows,
        "granularity": granularity, "reason": reason,
        "fingerprint": compute_fingerprint(headers),
    }
```

(c) In `ingest_preview`, sostituisci il blocco dal `for ef in extracted:` fino a prima di `db.commit()` (righe ~54-113) con:
```python
    with ThreadPoolExecutor(max_workers=_PREVIEW_WORKERS) as pool:
        parsed = list(pool.map(_parse_preview_file, extracted))  # ordine preservato

    previews: list[FilePreview] = []
    for ef, res in zip(extracted, parsed):
        if "error" in res:
            ds = Dataset(
                project_id=project_id, filename=ef.filename, status="failed",
                upload_id=upload_id, staging_path=ef.staging_path,
                file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
                warnings=[*ef.warnings, f"Lettura fallita: {res['error']}"],
            )
            db.add(ds)
            db.flush()
            previews.append(FilePreview(
                dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
                encoding=ef.encoding, delimiter=ef.delimiter, granularity="mention",
                fingerprint="", source_tool=None, will_skip=True,
                proposed_mapping=[], sample_rows=[], warnings=ds.warnings,
            ))
            continue

        headers = res["headers"]
        sample_rows = res["sample_rows"]
        granularity, reason = res["granularity"], res["reason"]
        fp = res["fingerprint"]
        template_row = (
            db.query(MappingTemplate)
            .filter(MappingTemplate.org_id == project.org_id, MappingTemplate.fingerprint == fp)
            .first()
        )
        template = template_row.mapping if template_row else None
        source_tool = template_row.source_tool if template_row else None
        proposals = propose_mapping(headers, sample_rows, template=template, suggester=suggester,
                                    db=db, org_id=project.org_id)
        will_skip = granularity == "aggregate"
        warnings = list(ef.warnings)
        if will_skip:
            warnings.append(f"File aggregato ({reason}) — supportato in M3")

        ds = Dataset(
            project_id=project_id, filename=ef.filename,
            status="preview", upload_id=upload_id, fingerprint=fp,
            file_format=ef.file_format, encoding=ef.encoding, delimiter=ef.delimiter,
            granularity=granularity, staging_path=ef.staging_path, warnings=warnings,
            source_tool=source_tool,
        )
        db.add(ds)
        db.flush()
        previews.append(FilePreview(
            dataset_id=ds.id, filename=ef.filename, file_format=ef.file_format,
            encoding=ef.encoding, delimiter=ef.delimiter, granularity=granularity,
            fingerprint=fp, source_tool=source_tool, will_skip=will_skip,
            proposed_mapping=[
                ColumnProposalOut(column=p.column, canonical_field=p.canonical_field,
                                  confidence=p.confidence, source=p.source,
                                  demoted_for=p.demoted_for)
                for p in proposals
            ],
            sample_rows=sample_rows, warnings=warnings,
        ))
```
(NB: la fase 2 è il codice di OGGI riorganizzato: il ramo failed usa `res["error"]` al posto di `exc`, il resto è identico riga per riga. `ef.warnings` è già stato eventualmente arricchito dal worker — ogni worker tocca solo il PROPRIO ef: thread-safe.)

- [ ] **Step 3: Run preview tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_preview_api.py -o addopts="" -q` → PASS (incluso il test pin dell'ordine).
Poi: `.venv/bin/python -m pytest -o addopts="" -q` → PASS (460 = 459 + 1 nuovo).

- [ ] **Step 4: SMOKE POSTGRES (obbligatorio)**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
for i in $(seq 1 20); do docker exec ri-citest-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_ingest_preview_api.py tests/test_extract.py -o addopts="" -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres reale.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ingest.py backend/tests/test_ingest_preview_api.py
git commit -m 'perf(ingest): parse del preview in parallelo (ThreadPool cap 3, ordine preservato)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** §A solo-calamine (riscrittura ramo xlsx, rimozione import/peek/fallback, 2 test rimossi, superstiti invariati) → Task 1 ✓; §B parallelo (worker puro, cap 3, ordine via `pool.map`, fase DB sequenziale identica, ramo failed identico, test isolamento+ordine) → Task 2 ✓; smoke Postgres → Task 2 Step 4 ✓; perf live (batch 10×22MB <60s, /ready reattivo) → fase finishing DOPO verifica che nessun import utente sia in corso ✓; confirm intatto ✓.

**Placeholder scan:** nessun TODO/TBD; il rinvio a `_preview_multi` è un adattamento a helper esistente con fallback esplicito mostrato.

**Type consistency:** `_parse_preview_file(ef: ExtractedFile) -> dict` con chiavi identiche tra worker (Task 2b) e consumer (Task 2c); `_PREVIEW_WORKERS=3` unico; il ramo failed produce esattamente la shape di oggi (`granularity="mention"`, `fingerprint=""`, `will_skip=True`); `res["error"]` = `str(exc)` → messaggio "Lettura fallita: …" identico.

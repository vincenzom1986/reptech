# Lettura download Brandwatch grezzi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** I download Brandwatch "Mention Data Export" (xlsx col preambolo, csv col preambolo, xlsx travestito da .csv) si caricano così come sono; i file normali restano byte-identici.

**Architecture:** Tutto in `app/ingest/extract.py`: un helper puro `_header_row_index` (euristica "prima riga con ≥60% del max di celle piene"), un helper `_clean_header_names` (placeholder `__UNNAMED__{j}` + dedup), sniffing `PK`+`xl/` in `_stage_one`, e i due rami di `read_dataframe` resi preamble-aware. Più un fix di wiring in `app/api/ingest.py` (oggi `ef.warnings` viene scartato dal preview).

**Tech Stack:** Python 3, polars, zipfile/csv stdlib; openpyxl SOLO nei test (già dipendenza runtime via `app/exports/excel.py`).

## Global Constraints
- NO migrazione, NO dipendenza nuova, NO LLM, NO smoke Postgres (nessun SQL toccato).
- File normali senza preambolo → `h == 0` → percorso attuale INVARIATO (gate esplicito in entrambi i rami).
- Warning testuali esatti: sniffing → `f"Estensione {ext} ma contenuto Excel: letto come xlsx"`; preambolo → `f"Rilevato preambolo: saltate {h} righe di intestazione"`.
- Sniffing xlsx: richiede una voce zip che inizi con `xl/` (marcatore specifico spreadsheet; `[Content_Types].xml` da solo NON basta — è comune a tutto OOXML, es. docx).
- Commit con due `-m` (subject + trailer), MAI printf con `\"`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ingest/extract.py` — helper puri `_header_row_index` + `_clean_header_names` + `_looks_like_xlsx`; `_stage_one` sniffa; `read_dataframe` preamble-aware.
- `backend/app/api/ingest.py:87` — il preview parte da `list(ef.warnings)` invece di scartarli (e il ramo lettura-fallita li include).
- `backend/tests/test_extract.py` — test puri + fixture sintetiche (openpyxl per il grid xlsx).
- `backend/tests/test_ingest_preview_api.py` — un test API: il warning sniffing arriva nel preview.

---

### Task 1: Helper puro `_header_row_index`

**Files:**
- Modify: `backend/app/ingest/extract.py` (aggiungere la funzione dopo `_detect_delimiter`, riga ~38)
- Test: `backend/tests/test_extract.py` (append)

**Interfaces:**
- Consumes: niente (pura, stdlib).
- Produces: `_header_row_index(counts: list[int]) -> int` — usata da Task 2 in `read_dataframe`.

- [ ] **Step 1: Write the failing tests**

Appendi in fondo a `backend/tests/test_extract.py` (il file importa già `extract_files`/`read_dataframe` da `app.ingest.extract`; aggiungi l'import della nuova funzione):

```python
from app.ingest.extract import _header_row_index


def test_header_row_index_normal_file_is_zero():
    # File normale: header in riga 0 (stesse celle dei dati) -> nessun salto.
    assert _header_row_index([50, 50, 50]) == 0


def test_header_row_index_brandwatch_xlsx_preamble():
    # BW xlsx: 7 righe meta (1-2 celle), header riga 7 (147), dati ~51.
    assert _header_row_index([1, 2, 2, 2, 2, 2, 2, 147, 51, 52]) == 7


def test_header_row_index_brandwatch_csv_preamble():
    # BW csv: 8 righe meta + 1 vuota, header riga 9 (136 campi).
    assert _header_row_index([1, 2, 2, 2, 2, 2, 2, 2, 0, 136, 136]) == 9


def test_header_row_index_empty_and_zero():
    assert _header_row_index([]) == 0
    assert _header_row_index([0, 0]) == 0
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_extract.py -o addopts="" -q`
Expected: FAIL/errore di collection — `ImportError: cannot import name '_header_row_index'`.

- [ ] **Step 3: Implement the helper**

In `backend/app/ingest/extract.py`, dopo `_detect_delimiter` (riga ~38), aggiungi:

```python
def _header_row_index(counts: list[int]) -> int:
    """Indice della prima riga "larga" (>= 60% del massimo di celle piene).

    Gli export con preambolo (Brandwatch "Mention Data Export" e simili) hanno
    righe di metadati con 1-2 celle prima della riga header vera; senza
    preambolo la riga 0 e' gia' la piu' larga -> ritorna 0 (percorso invariato).
    """
    if not counts:
        return 0
    mx = max(counts)
    if mx <= 0:
        return 0
    for i, c in enumerate(counts):
        if c >= 0.6 * mx:
            return i
    return 0
```

- [ ] **Step 4: Run to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_extract.py -o addopts="" -q`
Expected: PASS (8 test: 4 esistenti + 4 nuovi).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ingest/extract.py backend/tests/test_extract.py
git commit -m 'feat(ingest): euristica header row per export con preambolo' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: Sniffing + preamble-skip + wiring warnings

**Files:**
- Modify: `backend/app/ingest/extract.py` (`_stage_one`, `read_dataframe`, + helper `_clean_header_names`, `_looks_like_xlsx`)
- Modify: `backend/app/api/ingest.py:87` (e ramo except riga ~61)
- Test: `backend/tests/test_extract.py` (append), `backend/tests/test_ingest_preview_api.py` (append)

**Interfaces:**
- Consumes: `_header_row_index(counts: list[int]) -> int` (Task 1). `ExtractedFile` ha già `warnings: list[str]` (default `[]`).
- Produces: comportamento — `extract_files` stagia i .csv-PK-xl come xlsx; `read_dataframe` salta il preambolo e appende warning su `ef.warnings`; il preview li propaga.

- [ ] **Step 1: Write the failing tests (fixture sintetiche)**

Appendi in fondo a `backend/tests/test_extract.py`:

```python
def _make_xlsx_grid(path: str, rows: list[list]) -> None:
    """Costruisce un vero xlsx da una griglia di righe (openpyxl, gia' dipendenza)."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    wb.save(path)


_BW_XLSX_ROWS = [
    ["Mention Data Export"],
    ["Mentions", "1 to 5000 of 15546"],
    ["Project Id", "123"],
    ["Query Id", "[1, 2]"],
    ["Start Date", "Thu Jul 03"],
    ["End Date", "Fri Jul 03"],
    ["Xpage Type", "[news]"],
    [None, "Date", "Full Text", "Sentiment", "Page Type", "Reach", "Reach"],
    ["1", "2026-07-03", "ciao mondo", "positive", "twitter", "10", "20"],
    ["2", "2026-07-03", "altro post", "negative", "facebook", "5", "7"],
]


def test_read_excel_skips_brandwatch_preamble(tmp_path):
    xlsx_path = str(tmp_path / "bw.xlsx")
    _make_xlsx_grid(xlsx_path, _BW_XLSX_ROWS)
    ef = ExtractedFile("bw.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    # header vero (riga 7): cella vuota -> __UNNAMED__0, "Reach" duplicato -> Reach_2
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Page Type", "Reach", "Reach_2"]
    assert df.height == 2
    assert df.to_dicts()[0]["Full Text"] == "ciao mondo"
    assert any("saltate 7 righe" in w for w in ef.warnings)


def test_read_excel_without_preamble_unchanged(tmp_path):
    xlsx_path = str(tmp_path / "plain.xlsx")
    _make_xlsx_grid(xlsx_path, [["Author", "Message"], ["@joe", "hi"]])
    ef = ExtractedFile("plain.xlsx", "xlsx", None, None, xlsx_path)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert ef.warnings == []


_BW_CSV = (
    '"Mention Data Export"\n'
    '"Mentions","1 to 5000 of 15546"\n'
    '"Project Id","123"\n'
    '"Query Id","[1, 2]"\n'
    '"Start Date","Thu Jul 03"\n'
    '"End Date","Fri Jul 03"\n'
    '"Xpage Type","[news]"\n'
    '"Extra","meta"\n'
    "\n"
    '"","Date","Full Text","Sentiment","Page Type"\n'
    '"1","2026-07-03","ciao","positive","twitter"\n'
    '"2","2026-07-03","altro","negative","facebook"\n'
)


def test_read_csv_skips_brandwatch_preamble(tmp_path):
    files = extract_files([("bw.csv", _BW_CSV.encode("utf-8"))], str(tmp_path))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "csv"
    df = read_dataframe(ef)
    assert df.columns == ["__UNNAMED__0", "Date", "Full Text", "Sentiment", "Page Type"]
    assert df.height == 2
    assert df.to_dicts()[1]["Sentiment"] == "negative"
    assert any("saltate 9 righe" in w for w in ef.warnings)


def test_read_csv_without_preamble_no_warning(tmp_path):
    files = extract_files([("plain.csv", b"Author,Message\n@joe,hi\n")], str(tmp_path))
    ef = files[0]
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]
    assert ef.warnings == []


def test_csv_extension_with_xlsx_content_staged_as_xlsx(tmp_path):
    # Brandwatch a volte consegna un xlsx con estensione .csv (bytes PK + xl/).
    real_xlsx = str(tmp_path / "make.xlsx")
    _make_xlsx_grid(real_xlsx, [["Author", "Message"], ["@joe", "hi"]])
    data = open(real_xlsx, "rb").read()
    files = extract_files([("mentions (2).csv", data)], str(tmp_path / "staging"))
    assert len(files) == 1
    ef = files[0]
    assert ef.file_format == "xlsx"
    assert any("contenuto Excel" in w for w in ef.warnings)
    df = read_dataframe(ef)
    assert df.columns == ["Author", "Message"]


def test_zip_of_csv_named_csv_not_sniffed_as_xlsx(tmp_path):
    # Un PK SENZA xl/ (zip di csv rinominato) NON deve diventare xlsx.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("inner.csv", "A,B\n1,2\n")
    files = extract_files([("weird.csv", buf.getvalue())], str(tmp_path))
    assert len(files) == 1
    assert files[0].file_format != "xlsx"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_extract.py -o addopts="" -q`
Expected: i 6 nuovi FAIL (preambolo non saltato → colonne sbagliate; sniffing assente → file_format "csv"); gli 8 di prima PASS.

- [ ] **Step 3: Implement in `extract.py`**

(a) Dopo `_header_row_index`, aggiungi i due helper:

```python
def _clean_header_names(cells: list) -> list[str]:
    """Nomi colonna dalla riga header: vuoti -> __UNNAMED__{j}, duplicati -> suffisso _2/_3."""
    names: list[str] = []
    used: set[str] = set()
    for j, c in enumerate(cells):
        name = str(c).strip() if c is not None and str(c).strip() else f"__UNNAMED__{j}"
        base, k = name, 1
        while name in used:
            k += 1
            name = f"{base}_{k}"
        used.add(name)
        names.append(name)
    return names


def _looks_like_xlsx(data: bytes) -> bool:
    """True se i bytes sono un contenitore OOXML spreadsheet (xlsx travestito)."""
    if data[:4] != b"PK\x03\x04":
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return any(n.startswith("xl/") for n in zf.namelist())
    except zipfile.BadZipFile:
        return False
```

(b) In `_stage_one`, nel ramo `if ext in _DELIMITED:` aggiungi lo sniffing PRIMA della detection encoding:

```python
    if ext in _DELIMITED:
        if _looks_like_xlsx(data):
            return ExtractedFile(
                base, "xlsx", None, None, str(target),
                warnings=[f"Estensione {ext} ma contenuto Excel: letto come xlsx"],
            )
        encoding = _detect_encoding(data)
        ...  # resto invariato
```

(c) Sostituisci `read_dataframe` con la versione preamble-aware:

```python
def read_dataframe(ef: ExtractedFile) -> pl.DataFrame:
    if ef.file_format == "xlsx":
        raw = pl.read_excel(ef.staging_path, has_header=False)
        counts = [
            sum(1 for c in raw.row(i) if c is not None and str(c).strip())
            for i in range(min(20, raw.height))
        ]
        h = _header_row_index(counts)
        if h == 0:
            df = pl.read_excel(ef.staging_path)  # percorso attuale: file normali invariati
        else:
            df = raw.slice(h + 1)
            df.columns = _clean_header_names(list(raw.row(h)))
            ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
        return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
    raw_bytes = Path(ef.staging_path).read_bytes()
    text = raw_bytes.decode(ef.encoding or "utf-8", errors="replace")
    delimiter = ef.delimiter or ","
    counts = [
        sum(1 for cell in next(csvmod.reader([line], delimiter=delimiter), []) if cell.strip())
        for line in text.splitlines()[:20]
    ]
    h = _header_row_index(counts)
    df = pl.read_csv(
        io.BytesIO(text.encode("utf-8")),
        separator=delimiter,
        infer_schema_length=0,
        skip_rows=h,
    )
    if h > 0:
        df.columns = _clean_header_names(df.columns)
        ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
    return df
```

NB: nel ramo csv il rename `_clean_header_names` è gateato su `h > 0` → i csv normali restano byte-identici (anche con header patologici, comportamento odierno invariato).

- [ ] **Step 4: Run extract tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_extract.py -o addopts="" -q`
Expected: PASS (14 test).

- [ ] **Step 5: Wiring warnings nel preview (`app/api/ingest.py`)**

Riga 87, sostituisci:

```python
        warnings = [] if not will_skip else [f"File aggregato ({reason}) — supportato in M3"]
```

con:

```python
        warnings = list(ef.warnings)
        if will_skip:
            warnings.append(f"File aggregato ({reason}) — supportato in M3")
```

E nel ramo lettura-fallita (riga ~61), sostituisci `warnings=[f"Lettura fallita: {exc}"]` con `warnings=[*ef.warnings, f"Lettura fallita: {exc}"]` (così un .csv sniffato-xlsx che comunque non si legge mostra entrambe le cose).

- [ ] **Step 6: API test del wiring**

Appendi a `backend/tests/test_ingest_preview_api.py` (PRIMA leggi il file e riusa il suo pattern esatto di client/progetto/upload multipart — non inventare fixture):

```python
def test_preview_surfaces_extract_warnings(client, ...):  # adatta firma/seed al pattern del file
    # xlsx reale salvato con estensione .csv -> il preview deve mostrare il warning sniffing
    from openpyxl import Workbook
    import io as _io

    wb = Workbook(); ws = wb.active
    ws.append(["Author", "Message"]); ws.append(["@joe", "hi"])
    buf = _io.BytesIO(); wb.save(buf)
    r = client.post(
        f"/projects/{project_id}/ingest/preview",
        files=[("files", ("mentions.csv", buf.getvalue(), "text/csv"))],
    )
    assert r.status_code == 200
    f = r.json()["files"][0]
    assert f["file_format"] == "xlsx"
    assert any("contenuto Excel" in w for w in f["warnings"])
```

- [ ] **Step 7: Run full backend suite**

Run: `cd backend && .venv/bin/python -m pytest -o addopts="" -q`
Expected: PASS (409+, nessuna regressione — in particolare test_ingest_preview_api e test_ingest_confirm_api intatti).

- [ ] **Step 8: Commit**

```bash
git add backend/app/ingest/extract.py backend/app/api/ingest.py backend/tests/test_extract.py backend/tests/test_ingest_preview_api.py
git commit -m 'feat(ingest): leggi download Brandwatch grezzi (preambolo + csv travestito da xlsx)' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** §1 sniffing → Task 2 Step 3(b) + test travestito/zip-non-xl ✓; §2 helper puro → Task 1 ✓; §3 preamble-skip xlsx+csv, `__UNNAMED__`, dedup, warning → Task 2 Step 3(c) + test ✓; warning wizard → Step 5 wiring (scoperto: ingest.py:87 scartava ef.warnings) + Step 6 test API ✓; invarianza file normali → gate h==0 + 2 test espliciti no-preamble + suite ✓; confirm → riusa read_dataframe via Dataset.file_format (verificato, nessun cambio) ✓.

**Placeholder scan:** il test Step 6 ha una firma da adattare al pattern del file esistente — dichiarato esplicitamente con istruzione di leggere il file prima (fixture reali, non inventate); tutto il resto è codice completo.

**Type consistency:** `_header_row_index(list[int])->int` identica in Task 1/2; `_clean_header_names(cells: list)->list[str]` usata su `list(raw.row(h))` (xlsx) e `df.columns` (csv, list[str]) ✓; warning strings identiche tra impl e assert (substring "saltate 7/9 righe", "contenuto Excel") ✓.

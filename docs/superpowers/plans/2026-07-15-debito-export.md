# Debito sicuro + export lento — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Chiudere il debito noto a basso rischio e rendere l'export su dataset grandi a RAM costante e con time-to-first-byte immediato, senza toccare la semantica di analisi.

**Architecture:** `_fetch_rows` viene derivato da un generatore `_iter_rows` (single oracle → parità streaming/bulk per costruzione, stesso pattern di `peak_detail`); `mentions_csv` viene derivato da `mentions_csv_iter`. Il resto sono rifiniture contenute (write_only, semaforo, chiave cache, fixture, copy) più due test-pin che fissano comportamenti oggi non protetti.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 (`yield_per`), openpyxl (`write_only`), pytest, React+TS, vitest.

Spec: `docs/superpowers/specs/2026-07-15-debito-export-design.md`

## Global Constraints

- Branch: `debito-export-2026-07-15`. Trailer commit (due `-m`): `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.
- **Nessuna nuova dipendenza** (niente `lxml`). Nessuna migrazione.
- **Nessun cambiamento di semantica analitica**: `_fetch_rows` deve restare byte-identico per tutti i consumer esistenti; se cambia un valore restituito, il task è sbagliato.
- Backend test: `cd backend && pytest -p no:cacheprovider`. Frontend: `cd frontend && npx vitest run` + `npm run build`.
- Il frontend **non ha jsdom/testing-library**: si testano solo funzioni pure e `api.ts`. NIENTE component-test.
- Italiano per copy utente e commenti.

---

### Task 1: `_iter_rows` come oracolo unico + export CSV in streaming

**Files:**
- Modify: `backend/app/api/analytics.py:180-206` (scomposizione `_fetch_rows`)
- Modify: `backend/app/exports/csv.py`
- Modify: `backend/app/api/output.py:99-118` (route `export.csv`)
- Test: `backend/tests/test_exports.py`, `backend/tests/test_export_api.py`

**Interfaces:**
- Produces: `analytics._rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids) -> Select`; `analytics._row_to_dict(columns: tuple, record) -> dict`; `analytics._iter_rows(db, project_id, frm, to, channel, exclude_spam=True, exclude_duplicates=True, columns=_MENTION_COLUMNS, ids=None) -> Iterator[dict]`; `analytics._ROW_BATCH: int`; `csv.mentions_csv_iter(rows: Iterable[dict]) -> Iterator[bytes]`.
- Consumes: nulla dai task successivi.
- **Invariato**: `analytics._fetch_rows(...) -> list[dict]` (stessa firma, stesso output).

- [ ] **Step 1: Write the failing test** — parità streaming vs bulk, in `backend/tests/test_exports.py`:

```python
def test_mentions_csv_iter_matches_bulk():
    from app.exports.csv import mentions_csv, mentions_csv_iter
    streamed = b"".join(mentions_csv_iter(iter(ROWS)))
    assert streamed == mentions_csv(ROWS)
    assert streamed.startswith(b"id,")


def test_mentions_csv_iter_yields_progressively():
    """Chunk multipli: l'header non aspetta l'ultima riga (time-to-first-byte)."""
    from app.exports.csv import mentions_csv_iter
    chunks = list(mentions_csv_iter(iter(ROWS * 400)))
    assert len(chunks) > 1
    assert chunks[0].startswith(b"id,")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest tests/test_exports.py -k csv_iter -v`
Expected: FAIL — `ImportError: cannot import name 'mentions_csv_iter'`

- [ ] **Step 3: Write minimal implementation** — `backend/app/exports/csv.py` per intero:

```python
from __future__ import annotations

import csv
import io
from typing import Iterable, Iterator

from app.ingest.normalize import FIELD_TYPES

_HEADER = ["id"] + list(FIELD_TYPES)
_CHUNK_ROWS = 500


def mentions_csv_iter(rows: Iterable[dict]) -> Iterator[bytes]:
    """CSV a chunk: RAM costante e primo byte immediato sui dataset grandi.

    `mentions_csv` ne e' derivata → parita' bulk/streaming per costruzione.
    """
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=_HEADER, extrasaction="ignore")
    writer.writeheader()
    pending = 0
    for r in rows:
        writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in _HEADER})
        pending += 1
        if pending >= _CHUNK_ROWS:
            yield buf.getvalue().encode("utf-8")
            buf.seek(0)
            buf.truncate(0)
            pending = 0
    tail = buf.getvalue()
    if tail:
        yield tail.encode("utf-8")


def mentions_csv(rows: list[dict]) -> bytes:
    return b"".join(mentions_csv_iter(rows))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && pytest tests/test_exports.py -v`
Expected: PASS (inclusi i test CSV preesistenti, che sono l'oracolo)

- [ ] **Step 5: Write the failing test for `_iter_rows`** — in `backend/tests/test_export_api.py`:

```python
def test_iter_rows_matches_fetch_rows(client, db_session, seeded_project_id):
    """_fetch_rows e' derivata da _iter_rows → non possono divergere."""
    from app.api.analytics import _fetch_rows, _iter_rows
    bulk = _fetch_rows(db_session, seeded_project_id, None, None, None)
    streamed = list(_iter_rows(db_session, seeded_project_id, None, None, None))
    assert streamed == bulk
    assert len(bulk) > 0
```

> **Nota per l'implementer:** `db_session`/`seeded_project_id` sono nomi indicativi — usa le
> fixture reali già presenti in `tests/test_export_api.py` per creare un progetto con mention
> (guarda come fanno i test esistenti in quel file e riusa lo stesso setup, senza inventarne di nuove).

- [ ] **Step 6: Run test to verify it fails**

Run: `cd backend && pytest tests/test_export_api.py -k iter_rows -v`
Expected: FAIL — `ImportError: cannot import name '_iter_rows'`

- [ ] **Step 7: Scomponi `_fetch_rows`** in `backend/app/api/analytics.py`, sostituendo le righe 180-206 con:

```python
_ROW_BATCH = 1000


def _rows_stmt(project_id: int, frm: str | None, to: str | None, channel: str | None,
               exclude_spam: bool, exclude_duplicates: bool, columns: tuple,
               ids: list[int] | None):
    cols = [getattr(Mention, c) for c in columns]
    stmt = select(*cols).where(Mention.project_id == project_id)
    if frm:
        stmt = stmt.where(Mention.published_at >= datetime.combine(date.fromisoformat(frm), time.min, tzinfo=timezone.utc))
    if to:
        stmt = stmt.where(Mention.published_at <= datetime.combine(date.fromisoformat(to), time.max, tzinfo=timezone.utc))
    if channel:
        stmt = stmt.where(Mention.channel == channel)
    if exclude_spam:
        stmt = stmt.where(Mention.spam.isnot(True))
    if exclude_duplicates:
        stmt = stmt.where(Mention.is_duplicate.isnot(True))
    if ids is not None:
        stmt = stmt.where(Mention.id.in_(ids))
    return stmt


def _row_to_dict(columns: tuple, record) -> dict:
    row = dict(zip(columns, record))
    if "published_at" in row and row["published_at"] is not None:
        dt = row["published_at"]
        # Strip tzinfo so isoformat() is always naive-UTC (no +00:00 suffix),
        # consistent across SQLite (returns naive) and Postgres (returns tz-aware UTC).
        if dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        row["published_at"] = dt.isoformat()
    return row


def _iter_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True, columns: tuple = _MENTION_COLUMNS, ids: list[int] | None = None):
    """Righe a blocchi (RAM costante). `_fetch_rows` ne e' la versione materializzata."""
    stmt = _rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids)
    for record in db.execute(stmt.execution_options(yield_per=_ROW_BATCH)):
        yield _row_to_dict(columns, record)


def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True, columns: tuple = _MENTION_COLUMNS, ids: list[int] | None = None) -> list[dict]:
    return list(_iter_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids))
```

- [ ] **Step 8: Run test to verify it passes, then the WHOLE suite**

Run: `cd backend && pytest tests/test_export_api.py -k iter_rows -v`
Expected: PASS

Run: `cd backend && pytest -p no:cacheprovider -q`
Expected: tutti verdi. `_fetch_rows` alimenta ~15 consumer: se qualcosa si rompe qui, il refactor ha cambiato comportamento → **non aggirare il test, correggi il refactor**.

- [ ] **Step 9: Route CSV in streaming** — `backend/app/api/output.py`. Aggiungi l'import `from fastapi.responses import StreamingResponse`, l'import `_iter_rows` (accanto a `_fetch_rows`) e `mentions_csv_iter` (accanto a `mentions_csv`), poi sostituisci il corpo di `export_csv` (righe 111-118) con:

```python
    _require_project(db, project_id, ctx)
    ids = _resolve_brand_ids(db, project_id, brand)
    rows = _iter_rows(db, project_id, frm, to, channel, exclude_spam, exclude_duplicates, ids=ids)
    return StreamingResponse(
        mentions_csv_iter(rows), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}-mentions.csv"'},
    )
```

Cambia anche l'annotazione di ritorno di `export_csv` da `-> Response` a `-> StreamingResponse`.

- [ ] **Step 10: RISCHIO NOTO — verifica che la sessione DB sopravviva allo streaming**

`StreamingResponse` consuma il generatore **dopo** che l'endpoint ha ritornato: se la sessione
di `Depends(get_db)` fosse già chiusa, il body arriverebbe vuoto o solleverebbe. I test
esistenti di `export.csv` in `tests/test_export_api.py` leggono `r.content` (= consumano tutto
il body) → sono già la rete di sicurezza.

Run: `cd backend && pytest tests/test_export_api.py -v`
Expected: PASS con contenuto CSV completo (righe reali, non solo header).

Se falliscono con sessione chiusa/`DetachedInstanceError`: **non** aggirare con `list(...)` (annullerebbe il task) — apri una sessione dedicata dentro il generatore e riportalo nel report.

- [ ] **Step 11: Commit**

```bash
git add backend/app/api/analytics.py backend/app/exports/csv.py backend/app/api/output.py backend/tests/test_exports.py backend/tests/test_export_api.py
git commit -m "perf(export): CSV in streaming a RAM costante (_iter_rows oracolo unico)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 2: XLSX write-only

**Files:**
- Modify: `backend/app/exports/excel.py`
- Test: `backend/tests/test_exports.py`

**Interfaces:**
- Invariato: `mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes`.

- [ ] **Step 1: Write the failing test** — in `backend/tests/test_exports.py`:

```python
def test_mentions_workbook_streams_many_rows():
    """write_only: 5k righe senza tenere le celle in RAM; contenuto invariato."""
    from openpyxl import load_workbook
    rows = [dict(ROWS[0], id=i) for i in range(5000)]
    wb = load_workbook(io.BytesIO(mentions_workbook(rows, SUMMARY, INDICES)), read_only=True)
    ws = wb["Mentions"]
    assert ws.max_row == 5001  # header + 5000
    assert [c.value for c in next(ws.rows)][0] == "id"
```

- [ ] **Step 2: Run test to verify it fails or passes slowly**

Run: `cd backend && pytest tests/test_exports.py -k streams_many -v`
Expected: PASS ma lento (è il baseline pre-fix). **Questo test non è un RED**: fissa il
contenuto per non regredire nel passaggio a write_only. Il RED vero è impossibile qui (è un
cambio di modalità, non di comportamento) → dichiaralo nel report.

- [ ] **Step 3: Passa a write_only** — in `backend/app/exports/excel.py`, sostituisci le prime righe di `mentions_workbook`:

```python
def mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes:
    # write_only: openpyxl non tiene le celle in RAM (77k righe × 25 col su Test01).
    # Vincolo: niente wb.active, i fogli si creano SOLO con create_sheet() e si puo'
    # solo append() — che e' gia' l'unico uso qui.
    wb = Workbook(write_only=True)
    ws = wb.create_sheet(title="Mentions")
    ws.append(_HEADER)
    for r in rows:
        ws.append([_cell(r.get(k)) for k in _HEADER])

    s = wb.create_sheet("Summary")
```

Il resto della funzione (fogli Summary e salvataggio) resta invariato.

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests/test_exports.py tests/test_export_api.py -v`
Expected: PASS — stessi fogli, stessi valori. Se `wb.active`/`ws.title` sono usati altrove nel file, adattali a `create_sheet(title=...)`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/exports/excel.py backend/tests/test_exports.py
git commit -m "perf(export): workbook xlsx in write_only (RAM costante su dataset grandi)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 3: Igiene cache — clear autouse + brand normalizzato nella chiave

**Files:**
- Modify: `backend/tests/conftest.py:96-100` (sposta il clear in una fixture autouse)
- Modify: `backend/app/api/analytics.py` (`_panel_cache_key`)
- Test: `backend/tests/test_dashboard_cache.py` (o il file cache esistente; cercalo con `grep -rl "graph_cache.panels" backend/tests`)

**Interfaces:**
- Produces: `analytics._norm_brand(brand: str | None) -> str | None`.

- [ ] **Step 1: Write the failing test** — brand normalizzato:

```python
def test_panel_cache_key_normalizes_brand():
    """'ADM' e ' adm ' sono lo stesso filtro → una sola entry di cache."""
    from app.api.analytics import _norm_brand
    assert _norm_brand("ADM") == "adm"
    assert _norm_brand("  adm  ") == "adm"
    assert _norm_brand(None) is None
    assert _norm_brand("") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest backend/tests -k norm_brand -v` (dalla root: `cd backend && pytest tests -k norm_brand -v`)
Expected: FAIL — `ImportError: cannot import name '_norm_brand'`

- [ ] **Step 3: Implementa** — in `backend/app/api/analytics.py`, sopra `_panel_cache_key`:

```python
def _norm_brand(brand: str | None) -> str | None:
    """Chiave cache: 'ADM' e ' adm ' sono lo stesso filtro (match brand e' case-insensitive)."""
    if brand is None:
        return None
    b = brand.strip().lower()
    return b or None
```

Poi, in OGNI `_panel_cache_key(...)` che passa `brand` tra gli `extra`, sostituisci `brand` con `_norm_brand(brand)`. Trovali tutti con:

```bash
cd backend && grep -n "_panel_cache_key" app/api/analytics.py
```

**Non** toccare `_resolve_brand_ids` né la validazione 422: normalizzi SOLO la chiave di cache.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && pytest tests -k norm_brand -v`
Expected: PASS

- [ ] **Step 5: Clear cache autouse** — in `backend/tests/conftest.py`, aggiungi (vicino alle altre fixture, fuori da `client`):

```python
@pytest.fixture(autouse=True)
def _clear_caches():
    """Le cache sono per-processo e i DB di test riusano gli stessi project_id:
    senza clear un test legge il pannello calcolato dal test precedente."""
    from app.metrics import graph_cache
    graph_cache.clear()
    graph_cache.panels.clear()
    graph_cache.brand_ids.clear()
    graph_cache.exec_summary.clear()
    yield
```

Poi **rimuovi** le 4 righe di clear duplicate da dentro la fixture `client` (righe ~96-100), lasciando l'import `graph_cache` solo se ancora usato lì.

- [ ] **Step 6: Run the whole suite**

Run: `cd backend && pytest -p no:cacheprovider -q`
Expected: tutti verdi. Se un test ORA fallisce, stava passando per inquinamento di cache → è una scoperta, riportala nel report invece di ripristinare il clear in `client`.

- [ ] **Step 7: Commit**

```bash
git add backend/app/api/analytics.py backend/tests/conftest.py backend/tests/
git commit -m "test/fix: clear cache autouse + brand normalizzato nella chiave pannelli" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 4: Cap globale del parallelismo di preview

**Files:**
- Modify: `backend/app/api/ingest.py:39` (+ worker `_parse_preview_file`)
- Test: `backend/tests/test_ingest_preview_parallel.py` (o il file che testa la preview parallela; cercalo con `grep -rl "_PREVIEW_WORKERS" backend/tests`)

**Interfaces:**
- Produces: `ingest._PREVIEW_SEMAPHORE: threading.BoundedSemaphore`.

- [ ] **Step 1: Write the failing test**

```python
def test_preview_parsing_globally_capped(monkeypatch):
    """K richieste concorrenti non devono parsare 3K frame insieme: il tetto
    e' del PROCESSO, non della richiesta."""
    import threading
    from app.api import ingest

    live = 0
    peak = 0
    lock = threading.Lock()

    def fake_parse(*args, **kwargs):
        nonlocal live, peak
        with ingest._PREVIEW_SEMAPHORE:
            with lock:
                live += 1
                peak = max(peak, live)
            time.sleep(0.02)
            with lock:
                live -= 1
        return None

    threads = [threading.Thread(target=fake_parse) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak <= ingest._PREVIEW_WORKERS
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && pytest tests -k globally_capped -v`
Expected: FAIL — `AttributeError: module 'app.api.ingest' has no attribute '_PREVIEW_SEMAPHORE'`

- [ ] **Step 3: Implementa** — in `backend/app/api/ingest.py`, accanto a `_PREVIEW_WORKERS = 3`:

```python
import threading

_PREVIEW_WORKERS = 3
# Il pool e' per-richiesta: K preview concorrenti = 3K parsing insieme (RAM K× e GIL
# conteso). Il semaforo e' di MODULO → il tetto vale per il processo.
_PREVIEW_SEMAPHORE = threading.BoundedSemaphore(_PREVIEW_WORKERS)
```

Poi, dentro il worker `_parse_preview_file`, avvolgi **il solo parsing** (non la fase DB, che è già sequenziale):

```python
def _parse_preview_file(...):
    with _PREVIEW_SEMAPHORE:
        ...  # corpo attuale invariato
```

- [ ] **Step 4: Run tests**

Run: `cd backend && pytest tests -k "globally_capped or preview" -v`
Expected: PASS — inclusi i test di preview parallela esistenti (ordine dei risultati invariato).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ingest.py backend/tests/
git commit -m "fix(ingest): tetto globale al parsing di preview (semaforo di modulo)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 5: Due test-pin (tie-break età + esenzione demotion complementare)

**Files:**
- Test: `backend/tests/test_age_llm_api.py`, `backend/tests/test_mapping.py` (o il file che testa `_demote_duplicate_candidates`; cercalo con `grep -rl "demoted_for" backend/tests`)

**Interfaces:** nessuna — solo test.

- [ ] **Step 1: Pin del tie-break top-N** — in `backend/tests/test_age_llm_api.py`:

```python
def test_top_authors_tie_break_is_deterministic(client, ...):
    """_INTERACTIONS usa coalesce→0.0: sui dati reali moltissimi autori pareggiano
    a 0. Senza tie-break su author_handle il top-N non e' riproducibile."""
    # Semina DUE autori con 0 interazioni (nessun like/comment/share) e testo diverso,
    # riusando il setup del file (guarda `_seed`), poi:
    r = client.post(f"/projects/{pid}/age/refine?top_n=1")
    assert r.status_code == 202
    # attendi il job come fanno gli altri test di questo file, poi verifica che
    # l'autore promosso a age_source='llm' sia SEMPRE il primo per author_handle
    # (es. "@aaa" e non "@zzz"), su piu' esecuzioni.
```

> **Implementer:** riusa `_seed` e il pattern di attesa job già presenti nel file. Se il job è
> asincrono, l'assert deve essere sull'esito finale in DB, non sull'ordine interno.

- [ ] **Step 2: Run it**

Run: `cd backend && pytest tests/test_age_llm_api.py -k tie_break -v`
Expected: PASS (il tie-break esiste già — questo test lo **fissa**). Se fallisce, hai trovato un bug vero: riportalo.

- [ ] **Step 3: Pin dell'esenzione complementare (I-2)** — nel file dei test di mapping:

```python
def test_demotion_exemption_survives_empty_sample_column():
    """PIN — NON 'aggiustare' questo comportamento.

    Nei file LinkedIn reali `commentary` e' VUOTA nelle prime righe (i commenti stanno
    in fondo al file) → la sua maschera nel sample e' vuota → l'esenzione coperture-
    complementari scatta e il multi-mapping sopravvive, preservando il testo dei
    commenti. Chiedere min_cov > 0 la declasserebbe = PERDITA DI DATI.
    Vedi docs/superpowers/specs/2026-07-15-debito-export-design.md §6.
    """
    # sample_rows: colonna "content" piena, colonna "commentary" vuota nel sample,
    # entrambe proposte per canonical_field="text".
    # Atteso: NESSUNA delle due viene declassata (canonical_field resta "text" su
    # entrambe, demoted_for resta None).
```

> **Implementer:** costruisci `proposals` + `sample_rows` con lo stesso stile dei test già
> presenti per `_demote_duplicate_candidates` / `propose_mapping` in quel file.

- [ ] **Step 4: Run it**

Run: `cd backend && pytest tests -k "demotion_exemption or tie_break" -v`
Expected: PASS entrambi.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/
git commit -m "test: pin tie-break top-N eta' + esenzione demotion complementare (I-2)" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

### Task 6: Copy del wizard — canale e sentiment sono recuperabili

**Files:**
- Modify: `frontend/src/lib/coverage.ts`
- Modify: `frontend/src/components/ingest/FileMappingCard.tsx:49-53`
- Test: `frontend/src/lib/coverage.test.ts` (creane uno se non esiste; cerca con `ls frontend/src/lib/*.test.ts`)

**Interfaces:**
- Modifica: `reviewHintText(missingLabels: string[], opts?: { urlMapped?: boolean }): string` — il secondo parametro è **opzionale**, i chiamanti esistenti restano validi.

- [ ] **Step 1: Write the failing test** — in `frontend/src/lib/coverage.test.ts`:

```ts
import { describe, expect, test } from "vitest";
import { reviewHintText } from "./coverage";

describe("reviewHintText", () => {
  test("resta vuoto senza campi mancanti", () => {
    expect(reviewHintText([])).toBe("");
  });

  test("rassicura sul sentiment: si calcola dopo l'import", () => {
    const t = reviewHintText(["sentiment"]);
    expect(t).toContain("sentiment");
    expect(t).toContain("dopo l'import");
  });

  test("rassicura sul canale solo se l'URL e' mappato", () => {
    expect(reviewHintText(["canale"], { urlMapped: true })).toContain("URL");
    expect(reviewHintText(["canale"], { urlMapped: false })).not.toContain("URL");
  });

  test("i chiamanti senza opts continuano a funzionare", () => {
    expect(reviewHintText(["testo"])).toContain("Manca 1 campo chiave");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/lib/coverage.test.ts`
Expected: FAIL — le frasi di rassicurazione non esistono ancora.

- [ ] **Step 3: Implementa** — in `frontend/src/lib/coverage.ts`, sostituisci `reviewHintText`:

```ts
export function reviewHintText(
  missingLabels: string[],
  opts?: { urlMapped?: boolean },
): string {
  const n = missingLabels.length;
  if (n === 0) return "";
  const list = missingLabels.join(", ");
  const base =
    n === 1
      ? `Manca 1 campo chiave: ${list}. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`
      : `Mancano ${n} campi chiave: ${list}. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;

  // Canale e sentiment sono gli unici campi chiave recuperabili DOPO l'import:
  // senza dirlo, i JSON Apify (niente canale ne' sentiment) sembrano rotti e non lo sono.
  const notes: string[] = [];
  if (missingLabels.includes("canale") && opts?.urlMapped) {
    notes.push("Il canale viene dedotto dall'URL dove riconoscibile.");
  }
  if (missingLabels.includes("sentiment")) {
    notes.push('Il sentiment puoi calcolarlo dopo l\'import, da Dati → "Calcola sentiment mancante".');
  }
  return notes.length ? `${base} ${notes.join(" ")}` : base;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/lib/coverage.test.ts`
Expected: PASS

- [ ] **Step 5: Passa `urlMapped` dal componente** — in `frontend/src/components/ingest/FileMappingCard.tsx`, riga ~52, sostituisci:

```tsx
<span>{reviewHintText(coverage.filter((c) => !c.covered).map((c) => c.label))}</span>
```

con:

```tsx
<span>
  {reviewHintText(
    coverage.filter((c) => !c.covered).map((c) => c.label),
    { urlMapped: Object.values(file.mapping ?? {}).includes("url") },
  )}
</span>
```

> **Implementer:** verifica il nome reale del campo mapping su `file` (`FilePreview` in
> `src/api.ts`) — se non è `file.mapping`, usa la stessa fonte da cui il componente calcola già
> `coverage`, così le due cose non possono divergere.

- [ ] **Step 6: Verifica build e suite**

Run: `cd frontend && npx vitest run && npm run build`
Expected: tutti i test verdi, build pulita (`noUnusedLocals` è attivo).

- [ ] **Step 7: Commit**

```bash
git add frontend/src/lib/coverage.ts frontend/src/lib/coverage.test.ts frontend/src/components/ingest/FileMappingCard.tsx
git commit -m "fix(wizard): dì che canale e sentiment sono recuperabili dopo l'import" -m "Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Verifica finale (controller, dopo tutti i task)

- [ ] Suite intera SQLite: `cd backend && pytest -p no:cacheprovider -q`
- [ ] **Smoke Postgres throwaway** (il fetch è cambiato → obbligatorio):
  container `ri-citest-db` su :5544, MAI il DB reale.
  `TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest pytest -q`
- [ ] Frontend: `cd frontend && npx vitest run && npm run build`
- [ ] Smoke live su Test01 (77k): `export.csv` e `export.xlsx` — misurare **TTFB** e totale,
  confrontare col baseline (227s full / 76s brand) e riportare i numeri onesti.

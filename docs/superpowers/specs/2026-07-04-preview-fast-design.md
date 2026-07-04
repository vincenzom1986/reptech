# Preview veloce: peek solo-calamine + parse in parallelo — Design

**Data:** 2026-07-04
**Branch:** `preview-fast` (off `main` @4e076c5)
**Contesto:** regressione+perf misurate live. Preview di 10 ConversationStream reali (22MB l'uno, ~/Downloads/ADM) = **164s SENZA alcuna chiamata LLM** (gate di ieri funziona). Decomposizione misurata per file: peek openpyxl **1,9s** (sui sintetici costava 0,003s: i file reali hanno sharedStrings enormi che openpyxl carica per intero anche in read_only; Python puro → **GIL bloccato** → durante gli upload rallenta TUTTO il server, `/ready` a 243ms) + calamine 1,9s×(1-2 letture) + overhead container, **×10 file in sequenza**. Deciso con l'utente: A+B adesso, C (recompute_duplicates post-import, gira in-request su ~100k righe) rimandata come ondata separata.

## Decisioni
- **A. Peek openpyxl RIMOSSO → design solo-calamine** in `read_dataframe` (un solo motore = una sola semantica righe).
- **B. Parse dei file del preview in PARALLELO** (ThreadPool, cap 3) — solo la parte PURA; DB e ordine risultati sequenziali/deterministici.
- **Fuori (dichiarato):** C recompute_duplicates (delicato: semantica dedup — ondata propria); parallelizzare il confirm; cambiare l'euristica preambolo.

## Componenti

### A. `app/ingest/extract.py` — xlsx branch di `read_dataframe` solo-calamine
Nuovo flusso (sostituisce peek openpyxl + h_peek/h2 a due fasi):
```python
if ef.file_format == "xlsx":
    raw = pl.read_excel(ef.staging_path, has_header=False)   # UNICA fonte per l'indice
    n = min(20, raw.height)
    counts = [sum(1 for c in row if c is not None and str(c).strip()) for row in raw.head(n).rows()]
    h = _header_row_index(counts)
    if h == 0:
        df = pl.read_excel(ef.staging_path)   # percorso normale byte-identico (2ª lettura, calamine ~s)
    else:
        df = raw.slice(h + 1)
        df.columns = _clean_header_names(list(raw.row(h)))
        ef.warnings.append(f"Rilevato preambolo: saltate {h} righe di intestazione")
    return df.with_columns(pl.all().cast(pl.Utf8, strict=False))
```
**Si RIMUOVE:** import `load_workbook`, l'apertura file-object, il `try/except` del peek (openpyxl crashava sugli stylesheet BW: calamine li legge nativamente → il fallback non serve più), `wb.worksheets[0]`. La classe di bug "modello righe openpyxl ≠ calamine" sparisce per costruzione (indice e slice sullo STESSO frame).
**Perf:** file con preambolo = 1 lettura (oggi peek+1); file normali = 2 letture calamine (~uguale a oggi sui file reali, +decine di ms sui file piccoli — accettato); niente più GIL bloccato (calamine è Rust).
**Test:** gli esistenti su preambolo/righe-vuote/multi-foglio/csv-travestito restano (semantica invariata); i 2 test `test_read_excel_peek_failure_*` (monkeypatch di `load_workbook`) vengono **RIMOSSI** perché il code-path non esiste più — la loro ragione d'essere (file BW con stylesheet rotto) è coperta meglio: calamine li legge e basta (il test sul file multi-foglio e quello blank-row restano la rete). Il test multi-foglio resta valido: entrambe le letture usano calamine → stesso primo foglio per costruzione.

### B. `app/api/ingest.py` — parse del preview in parallelo (cap 3)
Oggi il loop `for ef in extracted:` fa TUTTO in sequenza. Split in due fasi:
- **Fase 1 — PARALLELA e PURA** (ThreadPoolExecutor, `_PREVIEW_WORKERS = 3`): per ogni `ef` un worker calcola e ritorna SOLO dati piccoli: `{headers, sample_rows (5), granularity, reason, fingerprint}` oppure `{error: str}` (l'except "Lettura fallita" per-file di oggi si sposta nel worker). Il DataFrame muore dentro il worker → memoria bounded da 3 parse concorrenti, non dal batch. `executor.map` preserva l'ordine dei file. Nessun accesso a `db` nei worker.
- **Fase 2 — SEQUENZIALE** (com'è oggi, invariata nella logica): per ogni risultato in ordine → template lookup, `propose_mapping`, `Dataset` insert, `FilePreview`. Gli errori di fase 1 producono il Dataset/FilePreview "failed" identico a oggi.
Con calamine che rilascia il GIL il parallelismo è reale: batch da 10 file ≈ tempo dei ~4 più lenti (~30-40s invece di 164).
**Cap 3 (costante `_PREVIEW_WORKERS`)**: memoria di picco ~3 DataFrame; il container ha 4GB. Niente config/env (YAGNI).

## Error handling / edge cases
- File corrotto in fase 1 → `{error}` → Dataset "failed" + gli altri procedono (comportamento odierno, solo spostato).
- 1 solo file → executor con 1 task, overhead nullo; ordine banale.
- Zip con molti file → il cap 3 limita comunque la concorrenza.
- Confirm INVARIATO (rilegge da staging come oggi, sequenziale, transazionale).

## Testing
- **Extract:** suite esistente (`test_extract.py`) con i 2 test monkeypatch-openpyxl rimossi; il resto deve passare INVARIATO (blank-row, multi-sheet, preamble xlsx/csv, csv-travestito, BadZipFile, no-preamble no-warning).
- **Preview API:** esistenti (single, multi-file, aggregate-skip, warnings) + 1 nuovo: multi-file con un file corrotto in mezzo → gli altri "ok" in ORDINE originale, il rotto "failed" (isolamento in parallelo).
- **SMOKE POSTGRES** (preview scrive Dataset; percorsi query invariati ma da esercitare): file test preview+extract su :5544.
- **Perf live (accettazione):** ri-upload del batch reale 10×22MB → target <60s (atteso 30-40s), log `/ready` reattivo durante l'upload; `mentions (5).xlsx` singolo → pochi secondi.

## Scope
**In:** A (extract solo-calamine + rimozione 2 test obsoleti) · B (fase 1 parallela cap 3 + 1 test isolamento errore).
**Fuori:** C recompute_duplicates; parallelizzare confirm; UI progress per-file; config del cap.

## Open questions
Nessuna (A+B approvate dall'utente coi pro/contro; cap 3 scelto per il limite 4GB del container).

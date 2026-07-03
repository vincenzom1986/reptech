# Lettura dei download Brandwatch grezzi (preambolo + csv-travestito) — Design

**Data:** 2026-07-03
**Branch:** `bw-extract` (off `main` @6d82127)
**Tipo:** fix ingest, backend-only (`app/ingest/extract.py`). No migrazione / no dipendenza nuova / no LLM.

## Problema (diagnosi sui file reali dell'utente, ~/Downloads)
I download Brandwatch "Mention Data Export" non si caricano. Tre difetti distinti, tutti in `extract.py`:

1. **xlsx con preambolo** (`mentions (5).xlsx`): 7 righe di metadati (1-2 celle piene: "Mention Data Export", "Mentions | 1 to 5000 of 15546", "Project Id", "Query Id", "Start Date", "End Date", "Xpage Type") prima della riga header vera (riga 7, 0-based, 147 celle piene). `read_dataframe` fa `pl.read_excel` secco → header = "Mention Data Export" + 147 colonne `__UNNAMED__N` → il wizard è inutilizzabile.
2. **CSV con preambolo** (`mentions.csv`): stesso preambolo in forma testo, 9 righe (7 metadati con 1-2 campi + 1 riga vuota), header vero al record 9 (136 campi). `pl.read_csv` inferisce lo schema dalla riga 1 (1 campo) → **ComputeError "found more fields than defined in 'Schema'"** → upload fallisce.
3. **"CSV" che è un xlsx travestito** (`mentions (2).csv`): i byte iniziano con `PK\x03\x04` e lo zip contiene `xl/worksheets/…` — Brandwatch consegna un xlsx con estensione .csv. `_stage_one` lo tratta come testo delimitato → decodifica garbage binario.

Verifiche empiriche già fatte (prototipo su file reali):
- xlsx: euristica header → riga 7; ricostruzione → 5000×148, colonne pulite incl. "Page Type" (che con l'ondata `review-hint` mappa a `channel`); prima colonna senza nome (numeri di riga) → placeholder; nessun nome duplicato in questo file (dedup comunque difensivo).
- csv: euristica → riga 9; `skip_rows=9` → 5000×136, colonne pulite (prima colonna nome vuoto `''` → placeholder).
- Vicini fuzzy/parsing: nessun impatto su file normali (senza preambolo l'euristica sceglie la riga 0 → comportamento attuale).

## Obiettivo
`extract_files` + `read_dataframe` leggono i download Brandwatch **così come sono** (senza pulizia manuale): contenitore riconosciuto dal contenuto, preambolo saltato, header vero usato per le colonne. File normali **byte-identici** a oggi.

## Componenti (tutti in `backend/app/ingest/extract.py`)

### 1. Sniffing contenitore in `_stage_one`
Se `ext ∈ _DELIMITED` ma `data[:4] == b"PK\x03\x04"`: aprire come zip; se una voce inizia con `xl/` o è `[Content_Types].xml` → è un xlsx: staged con `file_format="xlsx"` (encoding/delimiter None) + warning `"estensione .csv ma contenuto Excel: letto come xlsx"` sull'`ExtractedFile`. Se lo zip NON ha marcatori xl/ → comportamento attuale invariato (fuori scope trattare zip-di-csv rinominati). PK non-zip valido (raro) → fallback al percorso delimited attuale (try/except).

### 2. Helper puro `_header_row_index(counts: list[int]) -> int`
`counts` = celle/campi **pieni** per ciascuna delle prime ~20 righe. Ritorna il primo indice `i` con `counts[i] >= 0.6 * max(counts)`; lista vuota o max 0 → 0. Casi noti: BW xlsx `[1,2,2,2,2,2,2,147,51,…]` → 7; BW csv `[1,2,2,2,2,2,2,2,0,136,…]` → 9; file normale (header in riga 0) → 0; file 1-colonna → 0.

### 3. Preamble-skip in `read_dataframe`
- **xlsx:** leggere `pl.read_excel(path, has_header=False)`; calcolare `counts` (celle non-None e non-blank per riga, prime 20) → `h = _header_row_index(counts)`. Se `h == 0` → rileggere con `pl.read_excel(path)` semplice (percorso attuale, byte-identico sui file normali; costo = una lettura in più SOLO in preview/staging, accettato per la garanzia di invarianza). Se `h > 0` → nomi = riga `h` (cella vuota/None → `__UNNAMED__{j}`; duplicati dedupati con suffisso `_2`, `_3`, …), dati = slice da `h+1`, cast `pl.Utf8` come oggi.
- **csv/tsv:** parse leggero delle prime 20 **righe di testo** (ciascuna con `csv.reader([line], delimiter=…)` — le righe di preambolo sono record mono-riga, sicuro) → `counts` = campi non-blank → `h`. `pl.read_csv(..., skip_rows=h, infer_schema_length=0)` come oggi. Colonne con nome vuoto `''` → rename `__UNNAMED__{j}` + dedup.
- **Warning wizard:** se `h > 0`, append su `ef.warnings`: `f"Rilevato preambolo: saltate {h} righe di intestazione"` (il preview propaga `ef.warnings` → il wizard le mostra già; l'implementer verifica il wiring in preview).

## Data flow
Upload → `extract_files` (`_stage_one` ora sniffa il contenitore) → preview → `read_dataframe` (ora preamble-aware) → classify/fingerprint/mapping su header VERI → wizard con colonne giuste (e canale auto-mappato da "Page Type" dopo il merge di `review-hint`).

## Edge cases
- File normali senza preambolo → `h=0` → percorso attuale invariato (gate esplicito).
- Preambolo ma header con celle vuote (es. colonna numeri-riga) → `__UNNAMED__{j}`, resta non mappata nel wizard (finisce nel `raw`), nessun crash.
- Nomi header duplicati → dedup `_2` (polars rifiuta nomi duplicati).
- File più corto di 20 righe → conteggi su quel che c'è; vuoto → `h=0` e comportamento attuale (df vuoto/come oggi).
- `.csv` PK ma zip senza `xl/` → percorso attuale; PK corrotto → fallback delimited.
- Righe dati con celle piene ≥ header (51-53 su 147 nel file reale) → soglia 60% del max le esclude comunque perché il max è l'header stesso; se una riga dati superasse il 60% PRIMA dell'header non può accadere: l'header è per costruzione la prima riga "larga".

## Testing
- **Puri** (`tests/test_extract.py`, si aggiunge ai 4 esistenti): `_header_row_index` — normale→0, BW-xlsx-like→7, BW-csv-like→9, vuoto→0, max 0→0.
- **Fixture sintetiche** (nessun file reale nel repo): xlsx con preambolo costruito con openpyxl (7 righe meta + header con una cella vuota e un nome duplicato + 2 righe dati) → `read_dataframe` ritorna colonne giuste, `__UNNAMED__`, dedup, shape corretta, warning appeso; csv con preambolo (stringa) → idem via `skip_rows`; xlsx-bytes salvati come `foo.csv` → `extract_files` li stagia come `xlsx` con warning e `read_dataframe` li legge.
- **Invarianza:** i 4 test esistenti di `test_extract.py` + suite intera passano (file normali intatti).
- **Smoke live finale** (post-merge, con `review-hint`): upload dei 3 file reali (`mentions (5).xlsx`, `mentions.csv`, `mentions (2).csv`) → wizard con colonne vere, canale auto-mappato da "Page Type", import ok.
- Smoke Postgres NON necessario (nessun SQL; l'ingest scrive via ORM già coperto).

## Scope
**In:** sniffing PK→xlsx in `_stage_one` · helper puro `_header_row_index` · preamble-skip xlsx+csv/tsv in `read_dataframe` · warning "preambolo saltato" · test.
**Fuori:** zip-di-csv rinominati, altri formati (ods, xls legacy), pulizia di footer/righe totali, modifiche a classify/fingerprint/mapping (lavorano su header già corretti), UI.

## Open questions
Nessuna (euristica, soglia 60%, placeholder e warning decisi e verificati sui file reali).

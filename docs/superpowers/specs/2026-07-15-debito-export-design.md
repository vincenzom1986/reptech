# Debito sicuro + export lento — design

Data: 2026-07-15 · Branch: `debito-export-2026-07-15` (off main @940b9a8)

## Obiettivo

Chiudere il debito noto a basso rischio e ridurre il costo dell'export su dataset grandi
(227s full / 76s brand su Test01 77k), **senza toccare semantica di analisi**.

## Non-obiettivi (esplicitamente FUORI)

- **Diversità-in-SQL per /themes** (42s→~1,7s): tocca la semantica di match → rischio parità
  su un tab già lazy. Fermo per decisione.
- **Finestra di warm 6-19min**: è CPU-su-testo inerente (tokenizzazione wordcloud ~150s,
  scan brand ~190s). Non si chiude con una rifinitura; la leva vera sarebbe portare
  tokenizzazione/matching dentro Postgres (tsvector/pg_trgm) = ondata a sé.
- **I-2 "esenzione demotion banalmente vera"**: vedi §6. NON si fixa: il comportamento
  attuale è ciò che fa funzionare i file LinkedIn reali.
- Nuove dipendenze (niente `lxml`).

## 1. Export CSV in streaming

**Problema**: `export_csv` materializza `_fetch_rows` (77k dict, colonna `text` = 353MB su
Test01) e poi costruisce un `io.StringIO` da 353MB → RAM a picco + time-to-first-byte = tempo
totale. I 227s misurati non sono trasferimento (il detoast PG è ~23,5s): sono Python.

**Design — single oracle, parità per costruzione**:

`analytics.py` si scompone senza cambiare comportamento:

- `_rows_stmt(project_id, frm, to, channel, exclude_spam, exclude_duplicates, columns, ids)` → `Select`
  (la costruzione della query di `_fetch_rows`, estratta verbatim).
- `_row_to_dict(columns, record)` → `dict` (lo strip tz + isoformat, estratto verbatim).
- `_iter_rows(...)` → `Iterator[dict]`: esegue lo stmt con `yield_per(_ROW_BATCH)` e yielda
  `_row_to_dict` riga per riga.
- `_fetch_rows(...)` = `list(_iter_rows(...))`.

`_fetch_rows` resta l'API pubblica di tutti i consumer esistenti e **non può divergere**
dallo streaming perché ne è derivata (stesso pattern di `peak_detail` come oracolo unico).

`exports/csv.py`:
- `mentions_csv_iter(rows: Iterable[dict]) -> Iterator[bytes]` — yielda l'header e poi un
  chunk ogni `_CSV_CHUNK_ROWS` righe.
- `mentions_csv(rows) = b"".join(mentions_csv_iter(rows))` → i test esistenti restano validi
  e la parità streaming==bulk è per costruzione.

Route: `StreamingResponse(mentions_csv_iter(_iter_rows(...)), media_type="text/csv", headers=…)`.

**Atteso**: TTFB da ~227s a ~1s; RAM da ~picco-353MB a costante; totale ridotto (meno GC e
nessun buffer gigante) ma **ancora dominato dal fetch del testo** — nessuna promessa di 227s→10s.

## 2. Export XLSX write-only

`mentions_workbook` costruisce un `Workbook` normale: openpyxl tiene in RAM tutte le celle
(77k × 25 colonne). `Workbook(write_only=True)` streamma su disco temporaneo.

Vincoli write_only: `wb.active` è `None` → i fogli si creano SOLO con `wb.create_sheet(title=…)`,
e si può solo `append()` (nessuna scrittura per-cella/stili posticipati). Il codice attuale usa
già solo `append()` → il cambio è contenuto.

Firma invariata (`rows, summary, indices) -> bytes`), fogli e contenuti invariati: i test
esistenti (`load_workbook` + assert su celle) restano l'oracolo.

## 3. Igiene cache nei test (autouse)

Il clear delle 4 cache vive dentro la fixture `client`. I test che usano `raw_client` o il
solo `db` **non lo eseguono** → su DB freschi che riusano lo stesso `project_id` la cache di
un test precedente può essere letta da quello dopo (inquinamento cross-test silenzioso).

Fix: fixture `autouse=True` a livello di `conftest.py` che azzera `graph_cache` (le 4 istanze)
prima di ogni test; il clear dentro `client` diventa ridondante e si rimuove (una sola sede).
I registry `_JOBS` restano dove sono (dipendono dagli override di `client`).

## 4. Cap globale del parallelismo di preview

`ingest.py` crea `ThreadPoolExecutor(max_workers=_PREVIEW_WORKERS=3)` **per richiesta**: K
preview concorrenti = 3K thread che parsano frame Polars insieme → RAM K× e GIL conteso
(il problema che preview-fast aveva risolto per-richiesta ma non globalmente).

Fix: `_PREVIEW_SEMAPHORE = threading.BoundedSemaphore(_PREVIEW_WORKERS)` a livello modulo,
acquisito dentro il worker `_parse_preview_file` attorno al parsing. Il pool per-richiesta
resta (l'ordine dei risultati e la fase DB non cambiano), ma il numero di parsing **simultanei
nel processo** è ≤3 qualunque sia il numero di richieste.

## 5. Brand normalizzato nella chiave cache pannelli

`_panel_cache_key` riceve `brand` grezzo tra gli `extra`, mentre `_resolve_brand_ids` usa già
`brand.lower()` nella propria chiave. "ADM" e "adm" producono quindi 2 entry pannello per lo
stesso risultato: **spreco di cache, non un bug di correttezza**.

Fix: normalizzare (`strip().lower()`, `None` invariato) nel punto in cui `brand` entra nella
chiave. La validazione (422 su brand ignoto) resta dov'è, PRIMA della cache.

## 6. Test-pin: esenzione demotion complementare (I-2) — NON si fixa

Il follow-up I-2 diceva: «esenzione banalmente vera con colonna vuota nel sample (fix =
multi-mapping in ordine di coverage)». **Rivalutato: il fix romperebbe i file reali.**

`_demote_duplicate_candidates` calcola `min_cov = min(len(m) for m in masks)`; con una colonna
vuota nel sample `min_cov=0` → `threshold=0` → la maschera vuota non interseca nulla →
`complementary=True` → nessuna demotion. Sembra un difetto, ma è **il caso LinkedIn reale**:
`commentary` è vuota nelle prime 5 righe (i commenti stanno in fondo al file) e solo grazie a
questa esenzione sopravvive al mapping conservando il testo dei 25 commenti. Chiedere
`min_cov > 0` la declasserebbe → **perdita di dati**.

Il fix "ordine di coverage" richiederebbe di decidere chi vince sulle righe sovrapposte, ma in
`normalize_dataframe` l'ordine è quello del dict `mapping` **inviato dal frontend**, e la
semantica è "l'ultimo valore non-vuoto vince" (`normalize.py:187-193`). È una decisione di
design, non una rifinitura → ondata a sé, se mai servirà.

Azione qui: **test di regressione che fissa il comportamento attuale** (colonna vuota nel
sample → multi-mapping preservato), così nessuno lo "aggiusta" in perdita di dati, con
commento che rimanda a questa spec.

## 7. Test-pin: tie-break del top-N età

`age_llm._top_authors` ordina `SUM(_INTERACTIONS) DESC, author_handle` (il tie-break aggiunto
dalla review finale della Fase 2). Nessun test lo fissa; `_INTERACTIONS` usa `coalesce`→`0.0`,
quindi sui dati reali moltissimi autori pareggiano a 0 e senza tie-break il top-N non è
riproducibile.

Test: 2 autori a 0 interazioni → `top_n=1` sceglie sempre il primo per `author_handle`.

## 8. Copy hint del wizard (canale/sentiment recuperabili)

`reviewHintText` elenca i campi chiave mancanti in tono d'allarme. Ma due di quei campi sono
**recuperabili dopo l'import** e il wizard non lo dice:
- `channel` → dedotto per-riga da `url` (`normalize.channel_from_url`) quando l'URL è mappato;
- `sentiment` → calcolabile con "Calcola sentiment mancante" nella sezione Dati.

È il caso tipico dei JSON Apify (TikTok/LinkedIn: nessuna colonna canale né sentiment) che oggi
appaiono "⚠ da rivedere" pur essendo perfettamente importabili.

Fix (frontend puro): `reviewHintText(missingLabels, opts?: { urlMapped?: boolean })` aggiunge
una frase di rassicurazione mirata. Meccanismi validi per OGNI formato → nessun gate su JSON.

## Verifica

- TDD per ogni task; suite intera SQLite; **smoke Postgres throwaway :5544** (il fetch cambia).
- Frontend `vitest` + build (niente component-test: no jsdom).
- Smoke live: export.csv/xlsx su Test01 (77k) — misurare TTFB e totale prima/dopo.

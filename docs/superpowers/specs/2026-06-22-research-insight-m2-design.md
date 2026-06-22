# Research.Insight — M2 Design / Spec: motore di normalizzazione auto-adattivo (core + AI mapping)

- **Data:** 2026-06-22
- **Stato:** Approvato (design validato con l'utente in brainstorming)
- **Milestone:** M2 — cuore della Fase 1 (§5 dello spec di design del 2026-06-21)
- **Spec padre:** `docs/superpowers/specs/2026-06-21-research-insight-design.md`
- **Base di partenza:** M1 (walking skeleton) completato sul branch `m1-foundation`.

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
Trasformare l'ingest di M1 (un singolo CSV con mapping manuale) in un **motore auto-adattivo** che accetta export eterogenei (CSV/Excel/zip, più file insieme), ne riconosce struttura ed encoding, propone automaticamente il mapping verso il `mention schema` (template → euristica → LLM), lo fa **confermare/correggere** all'utente, normalizza, deduplica e scrive, **imparando** template riusabili.

### 1.2 In scope (M2)
- Ingest **multi-file**: CSV/TSV, Excel (`.xlsx`), e **zip** contenenti più file.
- **Sniffing** per-file: formato, encoding, delimitatore.
- **Classificazione granularità**: mention-level vs aggregato. Gli aggregati vengono **rilevati e saltati** con warning (la scrittura su `metrics_daily` è M3).
- **Fingerprint** del tool: hash stabile della struttura header.
- **Mapping colonne a 3 livelli**: template (per fingerprint) → euristica (alias + fuzzy) → **LLM** (solo colonne residue/ambigue) tramite un layer **multi-provider** (LiteLLM), con modello configurabile per costo.
- **Flusso a due fasi**: `preview` (anteprima mapping, nessuna scrittura) → `confirm` (l'utente valida/corregge → scrittura).
- **Staging lato server** per `upload_id`: i file estratti sono persistiti tra le due fasi (niente ri-upload).
- **Validazione + dedup** (per `external_id`, fallback `url`, nello scope del progetto).
- **Salvataggio/riuso template**: alla conferma il mapping validato viene salvato per quel fingerprint e riusato in automatico ai prossimi upload.
- **UI a wizard** (upload → review mapping → conferma → risultati).

### 1.3 Rimandato (M3+, esplicitamente fuori da M2)
- **Enrichment** lingua/sentiment quando mancanti nell'export.
- **Job async** con stato/ripresa e polling (M2 resta sincrono; lo staging per `upload_id` prepara comunque il terreno).
- **`metrics_daily`** e scrittura degli aggregati (in M2 si rilevano e si saltano).
- Indici proprietari, dashboard, export, ask-your-data (trasversali, M3/M4).

### 1.4 Decisione di compatibilità
L'endpoint M1 `POST /projects/{id}/ingest/csv` viene **rimosso** e sostituito dal flusso a due fasi `preview`/`confirm`. Si mantiene **una sola strada** di ingest. Il relativo test M1 (`test_ingest_api.py`) viene riscritto sul nuovo flusso.

---

## 2. Modello dati

### 2.1 Nuova tabella `mapping_templates`
Template riusabile del motore: dato un fingerprint di struttura, ricorda il mapping validato dall'utente.

| Campo | Tipo | Note |
|---|---|---|
| `id` | int PK | |
| `fingerprint` | str, **unique**, index | sha1 esadecimale della struttura header |
| `source_tool` | str \| None | etichetta tool (es. "Brandwatch"), opzionale |
| `mapping` | JSON | `{source_column: canonical_field}` |
| `sample_headers` | JSON | lista header normalizzati (debug/ispezione) |
| `times_used` | int, default 0 | incrementato a ogni riuso in confirm |
| `created_at` | datetime | `server_default=now()` |
| `updated_at` | datetime | aggiornato all'upsert |

### 2.2 Estensione `datasets`
Una riga `datasets` per **ogni file** di un upload, raggruppate da `upload_id`.

Campi aggiunti rispetto a M1:
- `upload_id` (str, index) — raggruppa i file caricati nello stesso `preview`.
- `fingerprint` (str \| None) — struttura header del file.
- `mapping` (JSON \| None) — mapping confermato e usato.
- `warnings` (JSON \| None) — lista di stringhe/oggetti di warning (file aggregato, righe scartate, fallback LLM, ecc.).
- `file_format` (str \| None) — `csv` | `tsv` | `xlsx`.
- `encoding` (str \| None) — es. `utf-8`, `latin-1`.
- `delimiter` (str \| None) — per i delimitati.
- `granularity` (str \| None) — `mention` | `aggregate`.
- `staging_path` (str \| None) — path del file estratto in staging (nullo dopo cleanup).

`status` (str) ora ∈ `preview` | `done` | `skipped` | `failed` (M1 usava solo `done`).

### 2.3 `metrics_daily`
**Non creata in M2.** Il classificatore segnala solo che un file è aggregato; la tabella e la scrittura arrivano in M3.

### 2.4 Migrazione
Una migration Alembic additiva: crea `mapping_templates`, aggiunge le colonne a `datasets`. Nessun dato esistente da migrare (M1 è ancora in sviluppo). I test backend girano su SQLite in-memory: mantenere tipi portabili (`JSON`, non `JSONB`).

---

## 3. Motore di normalizzazione (`backend/app/ingest/`)

Moduli **puri e testabili in isolamento** (TDD). Ogni funzione ha input → output deterministico, tranne il layer LLM (dietro interfaccia mockabile).

### 3.1 `extract.py` — estrazione & sniffing
- `extract_files(uploads) -> list[ExtractedFile]`: se un upload è uno zip, lo apre (stdlib `zipfile`) ed enumera i file interni; salta directory e file non supportati (loggati come warning).
- Per ogni file: rileva `file_format` (estensione + contenuto), `encoding` (via **charset-normalizer**), `delimiter` per i delimitati (via `csv.Sniffer` su un campione).
- `ExtractedFile` = `{filename, file_format, encoding, delimiter, staging_path}`.
- Lettura in **Polars** demandata a `read.py`/funzione dedicata: CSV/TSV con `pl.read_csv(sep, encoding, infer_schema_length=0)` (tutto stringa, come M1); Excel con **fastexcel** (`pl.read_excel`). Il primo foglio dell'Excel in M2 (multi-foglio → warning + primo foglio; foglio multiplo pieno è M3).

### 3.2 `classify.py` — granularità
- `classify(headers, sample_rows) -> ("mention"|"aggregate", reason: str)`.
- Euristica: **mention** se sono presenti colonne riconducibili a testo/autore/url/external_id; **aggregate** se dominano colonne metrica + un'unica colonna data con poche date distinte e nessun contenuto testuale per riga. La logica è soglia-based e documentata; in caso di incertezza si assume `mention` (più sicuro: l'utente vede il mapping e può ignorare).

### 3.3 `fingerprint.py` — impronta struttura
- `normalize_header(h) -> str`: lowercase, trim, collassa spazi/punteggiatura, rimuove caratteri non alfanumerici ridondanti.
- `fingerprint(headers) -> str`: header normalizzati → **set ordinato** → `sha1` esadecimale. Stabile rispetto all'ordine delle colonne; due export con lo stesso set di header → stesso fingerprint.

### 3.4 `mapping.py` — proposta di mapping a 3 livelli
- `propose_mapping(headers, sample_rows, *, template, suggester) -> list[ColumnProposal]` dove `ColumnProposal = {column, canonical_field|None, confidence: float, source: "template"|"heuristic"|"ai"|"unmapped"}`.
- **Livello 1 — template:** se `template` (trovato per fingerprint) esiste, applica il suo mapping (`source=template`, `confidence=1.0`). Le colonne non coperte dal template passano ai livelli successivi.
- **Livello 2 — euristica:** dizionario di **alias** per ogni campo canonico (es. `author_handle ← {author, user, handle, screen name, autore, profilo, ...}`, `text ← {message, post, content, testo, contenuto, ...}`, `published_at ← {date, datetime, data, published, timestamp, ...}`, ecc.) + match su header normalizzato + **fuzzy** (`rapidfuzz`, soglia configurabile). Sopra soglia → `source=heuristic`.
- **Livello 3 — LLM:** le colonne ancora non risolte (o sotto soglia) vanno al `MappingSuggester` (vedi §3.6) con header + valori campione + lista campi canonici e descrizioni → `source=ai`. Se l'LLM non è disponibile o fallisce → quelle colonne restano `source=unmapped` (l'utente le imposta in UI). **Mai bloccante.**
- Il dizionario di alias vive in `mapping.py` (italiano + inglese), accanto a `FIELD_TYPES` di `normalize.py`.

### 3.5 `dedup.py` — deduplica
- `dedup(records, existing_keys) -> (kept, skipped_count)`: chiave = `external_id` se presente, altrimenti `url`; record senza entrambi non sono deduplicabili (passano). Deduplica **dentro il batch** e **contro le mentions già nel progetto** (`existing_keys` caricate dal DB per `project_id`). I duplicati finiscono in `rows_skipped` con warning.

### 3.6 `ai/` — layer LLM multi-provider
- `ai/llm.py`: wrapper sottile su **LiteLLM**. `complete(messages, *, model=None, response_format=None) -> str`. Il modello default viene da `settings.llm_model` (es. `anthropic/claude-...`), sovrascrivibile per chiamata. LiteLLM instrada al provider giusto in base al prefisso del modello e alle chiavi nel `.env`. (Tracking costi/fallback di LiteLLM disponibili, configurazione minima in M2.)
- `ai/mapping_suggest.py`: definisce l'interfaccia `MappingSuggester` con `suggest(headers, sample_rows, unresolved_columns) -> dict[column, canonical_field|None]`. Implementazione `LiteLLMMappingSuggester` costruisce il prompt (colonne + valori campione + elenco campi canonici con descrizione, richiesta di output **JSON strutturato**), chiama `llm.complete`, valida l'output contro i campi canonici noti (scarta target inventati). Nei test si inietta un `FakeMappingSuggester` deterministico → **nessuna chiamata reale**.
- Riferimento per l'adapter Anthropic e gli id modello: consultare la skill `claude-api` in fase di implementazione.

### 3.7 `normalize.py` (esistente)
Riusato invariato per il type-casting (`coerce_value`, `FIELD_TYPES`, `normalize_dataframe`). Il motore M2 produce, dopo la conferma, lo stesso formato di record `{canonical_field: value, ..., raw: {...}}` che M1 già scrive in `mentions`.

---

## 4. API a due fasi (`backend/app/api/ingest.py`)

### 4.1 `POST /projects/{project_id}/ingest/preview`
- **Input:** multipart `files[]` (uno o più tra `.csv`, `.tsv`, `.xlsx`, `.zip`).
- **Azione:** valida il progetto (404 se assente) → `extract_files` → stagea ogni file in `STAGING_DIR/{upload_id}/` → per ogni file: legge (Polars), `classify`, `fingerprint`, lookup template per fingerprint, `propose_mapping` → crea una riga `datasets` con `status=preview` (con meta sniffate, `upload_id`, `staging_path`).
- **Output `IngestPreview`:**
  ```json
  {
    "upload_id": "…",
    "files": [{
      "dataset_id": 1,
      "filename": "export.csv",
      "file_format": "csv", "encoding": "utf-8", "delimiter": ",",
      "granularity": "mention",
      "fingerprint": "…",
      "source_tool": null,
      "will_skip": false,
      "proposed_mapping": [
        {"column": "Author", "canonical_field": "author_handle", "confidence": 0.95, "source": "heuristic"},
        {"column": "Msg",    "canonical_field": "text",          "confidence": 0.80, "source": "ai"}
      ],
      "sample_rows": [ {"Author": "@joe", "Msg": "love it"} ],
      "warnings": []
    }]
  }
  ```
- I file aggregati hanno `will_skip=true` + warning; restano in `preview` ma non sono importabili.

### 4.2 `POST /projects/{project_id}/ingest/confirm`
- **Input JSON:**
  ```json
  {
    "upload_id": "…",
    "files": [{"dataset_id": 1, "mapping": {"Author": "author_handle", "Msg": "text"}, "source_tool": "Brandwatch"}]
  }
  ```
- **Azione per file:** carica il file dallo `staging_path` → `normalize_dataframe(df, mapping)` → validazione (scarta righe con tutti i campi canonici `None`) → `dedup` → scrive `mentions` → aggiorna `datasets` (`status=done`, `rows_total/ok/skipped`, `mapping`, `warnings`) → **upsert `mapping_templates`** per `(fingerprint → mapping, source_tool)` con `times_used += 1`. I file `will_skip` (aggregati) → `status=skipped`. Errori sul singolo file → `status=failed` + warning, gli altri proseguono.
- **Cleanup:** rimuove `STAGING_DIR/{upload_id}/` e azzera `staging_path`.
- **Output:** lista `IngestResult` per file (`dataset_id, filename, status, rows_total, rows_ok, rows_skipped, warnings`).

### 4.3 Staging
- `STAGING_DIR` configurabile (default `./.staging` o `/tmp/research_insight_staging`), gitignorato.
- Sweep best-effort dei `preview` abbandonati oltre una TTL (es. all'avvio o a inizio `preview`); non è un job schedulato (quello è M3).

---

## 5. Frontend (wizard a 2 step)

- **`UploadPanel`** (riscritto): input file **multiplo** (`accept=".csv,.tsv,.xlsx,.zip"`, `multiple`) → `previewIngest` → salva `upload_id` + anteprima e passa allo step di review. Rimosso il textarea del mapping JSON manuale di M1.
- **`MappingReview`** (nuovo): una **card per file** con filename, meta rilevati (formato/encoding/delimitatore), **badge granularità** (warning evidente se aggregato → non importabile), e una **tabella mapping editabile**: per ogni colonna sorgente una `select` dei campi canonici (+ opzione "ignora"), **badge confidenza**, **tag sorgente** (template/euristica/AI), e qualche valore campione. Bottone "Conferma e importa" → `confirmIngest` → mostra gli esiti per file.
- **`MentionsTable`** invariata; ricarica dopo la conferma.
- **`api.ts`**: aggiunge `previewIngest(projectId, files: File[])`, `confirmIngest(projectId, payload)` e i tipi `IngestPreview`, `FilePreview`, `ColumnProposal`, `ConfirmPayload`, `IngestResult`.
- I campi canonici per la `select` sono esposti dal backend (es. `GET /schema/fields` → lista `{field, type, description}`) così UI e backend restano allineati su un'unica fonte.

---

## 6. Gestione errori (fault-tolerant)

- **File rotto** in un batch → quel `dataset` va `failed` + warning; gli altri proseguono.
- **Encoding/formato non gestibile** → warning, file `failed`, non bloccante.
- **LLM non disponibile/errore/timeout** → **fallback all'euristica**; colonne non risolte restano `unmapped` da impostare in UI; preview mai bloccata.
- **File aggregato** → `skipped` con warning chiaro.
- **Righe non valide** → scartate e contate in `rows_skipped` (loggate nei warning del dataset).
- **Duplicati** → contati in `rows_skipped` con motivo dedup.
- Ogni esito è scritto sul record `datasets` e mostrato in UI (l'utente vede subito se un file è stato letto bene).

---

## 7. Config & dipendenze

### 7.1 `.env.example` (aggiunte)
```
LLM_MODEL=anthropic/claude-sonnet-4-6      # sovrascrivibile per costo (es. openai/…, openrouter/…)
ANTHROPIC_API_KEY=                          # chiave per-provider (vuota di default)
OPENAI_API_KEY=
STAGING_DIR=./.staging
```
`config.py`: aggiunge `llm_model`, `staging_dir` (le chiavi provider sono lette da LiteLLM dall'ambiente). Nessun segreto committato.

### 7.2 Nuove dipendenze backend
`litellm`, `charset-normalizer`, `rapidfuzz`, `fastexcel` (engine Excel per Polars). zip via stdlib `zipfile`.

---

## 8. Testing

- **pytest (TDD sui moduli puri):**
  - `fingerprint`: stabilità rispetto all'ordine colonne; stessi header → stesso hash.
  - `mapping` euristico: su **fixture sintetiche** stile Brandwatch/Talkwalker/Meltwater (header reali ma dati finti) → mapping atteso.
  - `classify`: casi mention-level vs aggregato.
  - `dedup`: per `external_id`/`url`, dentro batch e contro DB.
  - `extract`: estrazione zip, sniffing encoding/delimitatore, lettura Excel.
  - **template salva+riusa**: secondo upload con stesso fingerprint → proposta `source=template`.
  - **API preview/confirm**: con `FakeMappingSuggester` deterministico (nessuna chiamata reale); inclusi i percorsi `skipped` (aggregato) e `failed` (file rotto).
- **Vitest (frontend):** funzioni `api.ts` + logica del wizard (riduzione mapping, validazione conferma).
- **Verifica e2e (Playwright):** upload (zip con 2 file) → review mapping → conferma → mentions visibili; più una verifica live del mapping AI quando è presente una chiave provider.

---

## 9. Struttura file (delta rispetto a M1)

```
backend/app/
├── ingest/
│   ├── normalize.py          # (esistente)
│   ├── extract.py            # nuovo: zip/sniffing/lettura Polars
│   ├── classify.py           # nuovo: granularità
│   ├── fingerprint.py        # nuovo: hash struttura
│   ├── mapping.py            # nuovo: proposta 3 livelli + alias
│   ├── dedup.py              # nuovo
│   └── ai/
│       ├── __init__.py
│       ├── llm.py            # nuovo: wrapper LiteLLM
│       └── mapping_suggest.py# nuovo: MappingSuggester + LiteLLM impl
├── models/
│   ├── dataset.py            # esteso
│   └── mapping_template.py   # nuovo
├── schemas/
│   ├── ingest.py             # nuovo: IngestPreview, FilePreview, ConfirmPayload, IngestResult
│   └── …
├── api/
│   ├── ingest.py             # riscritto: preview + confirm
│   └── schema.py             # nuovo: GET /schema/fields
└── alembic/versions/xxxx_m2_engine.py   # nuovo

frontend/src/
├── components/
│   ├── UploadPanel.tsx       # riscritto: multi-file → preview
│   ├── MappingReview.tsx     # nuovo: wizard review
│   └── MentionsTable.tsx     # invariato
└── api.ts                    # esteso
```

---

## 10. Criteri di completamento (Definition of Done M2)

1. Upload di uno **zip con più CSV/Excel** → preview con sniffing, fingerprint, granularità e mapping proposto per ogni file.
2. Mapping proposto da **euristica** sui casi ovvi e da **LLM** (via LiteLLM, modello configurabile) sui residui, con **fallback** all'euristica se l'LLM non è disponibile.
3. **Conferma/correzione** in UI → scrittura `mentions` + dedup + record `datasets` con esiti/warning.
4. Il mapping confermato è **salvato come template** e **riusato** automaticamente a un secondo upload con lo stesso fingerprint.
5. File **aggregati rilevati e saltati** con warning (nessuna scrittura sporca).
6. Suite **pytest** e **vitest** verdi; **e2e Playwright** del flusso a due fasi verificato; build frontend pulita.

---

## 11. Self-review (in fase di design)

- **Coerenza con lo spec padre (§5):** estrazione/sniffing ✅ · classificazione granularità ✅ (aggregato saltato, scrittura M3) · fingerprint ✅ · mapping template→AI ✅ (+ livello euristico intermedio per costo) · normalizzazione Polars ✅ (riuso M1) · validazione+dedup ✅ · scrittura+raw ✅ · enrichment ⏭️ M3 · job async ⏭️ M3 (staging predisposto).
- **Provider-agnostico:** requisito utente esplicito → layer LiteLLM, modello configurabile per costo; nessun lock-in Anthropic. ✅
- **Testabilità:** moduli puri deterministici; LLM dietro interfaccia mockata; fixture sintetiche per-tool. ✅
- **Scope:** focalizzato e pianificabile in un singolo piano di implementazione (no enrichment/async/metrics_daily). ✅
- **Ambiguità risolte:** `ingest/csv` M1 **rimosso** a favore del flusso a due fasi; aggregati **saltati con warning**; staging **lato server per upload_id**.

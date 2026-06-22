# Research.Insight — M4 (primo taglio) Design / Spec: AI insight + Export

- **Data:** 2026-06-22
- **Stato:** Approvato (design validato con l'utente in brainstorming)
- **Milestone:** M4 "output" — **primo sotto-progetto: AI insight + Export** (§8 dello spec di design del 2026-06-21)
- **Spec padre:** `docs/superpowers/specs/2026-06-21-research-insight-design.md`
- **Base di partenza:** M1 + M2 + M3 consolidati su `main`.

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
Rendere l'analisi **condivisibile e narrabile**: un **report AI** che racconta a parole cosa dicono i dati (temi, anomalie, raccomandazioni) restando ancorato ai numeri reali, e un **export** Excel/CSV per condividere o ri-analizzare. Entrambi operano sulla stessa vista filtrata della dashboard M3.

### 1.2 In scope (questo sotto-progetto M4)
- **AI insight**: generazione di un report narrativo **JSON strutturato** via il layer LLM esistente (LiteLLM), ancorato a un **digest numerico** (metriche M3) + un **campione di testi reali**. Persistenza dell'ultimo insight per progetto.
- **Export**: file **Excel** a due fogli (Mentions + Summary) e **CSV** del dataset normalizzato, che rispettano i filtri correnti.
- **Frontend**: terzo tab **"Report"** con pannello Insight (genera/rigenera + rendering) e pannello Export (download Excel/CSV). Sollevamento dello stato `filters` a livello App per condividerlo tra Dashboard e Report.

### 1.3 Rimandato (sotto-progetti M4 successivi / oltre)
- Slide **PPTX**; **ask-your-data** (NL query).
- Export su Canva (MCP); scheduling/automazione report.
- Auth/multi-tenant/billing (productization, M5).

### 1.4 Direzione di prodotto
M4 resta interno single-user ma **scoped per `project_id`** e modulare (insight ed export dietro interfacce isolate), per non chiudere le porte alla productization esterna.

---

## 2. AI insight

### 2.1 Digest builder (puro, TDD) — `backend/app/ai/digest.py`
- `build_digest(rows: list[dict], config: dict) -> dict` — da mentions filtrate produce un digest compatto:
  - metriche da `app.metrics.aggregate.summarize(rows)` (totali, sentiment_breakdown, trend, channel_breakdown, top_authors, top_posts);
  - indici da `app.metrics.indices.visibility_index(daily_visibility_components(rows), config["visibility_weights"])` e `reputational_impact_index(rows, config)` (valori, coverage, fallbacks);
  - `text_sample`: campione **limitato** di testi reali rappresentativi, da `select_text_sample(rows)`.
- `select_text_sample(rows, per_bucket: int = 3, top: int = 5) -> list[dict]` — i `top` post per reach + fino a `per_bucket` testi per ciascun bucket sentiment (positive/neutral/negative), deduplicati per `id`; ogni elemento `{id, author_handle, text, sentiment, reach, channel, published_at}` con testo troncato (es. 280 char). Tetto complessivo (es. ≤ 20 testi) per contenere payload/costo.

### 2.2 Generatore (interfaccia mockabile) — `backend/app/ai/insight.py`
- `InsightGenerator` (Protocol): `generate(digest: dict) -> dict` → ritorna l'insight strutturato validato.
- `FakeInsightGenerator(result: dict)` — deterministico per i test (**nessuna chiamata reale**).
- `LiteLLMInsightGenerator(complete_fn=None)` — costruisce il prompt dal digest (istruisce: usa SOLO i numeri del digest e i testi del campione, cita le evidenze, rispondi in JSON con lo schema dato), chiama `app.ingest.ai.llm.complete` (LiteLLM, `settings.llm_model`), e **valida/parsa** l'output (estrazione JSON difensiva come il mapping AI di M2; campi e tipi normalizzati; liste vuote se mancanti).
- Dependency `get_insight_generator()` (come `get_mapping_suggester` di M2), sovrascritta nei test con `FakeInsightGenerator`.
- Riferimento per modello/prompt Anthropic: consultare la skill `claude-api` in fase di implementazione (il default `LLM_MODEL` è configurabile).

### 2.3 Schema JSON dell'insight
```json
{
  "summary": "string (1 paragrafo)",
  "themes":          [{"title": "string", "detail": "string", "evidence": "string"}],
  "anomalies":       [{"title": "string", "detail": "string", "evidence": "string"}],
  "recommendations": [{"title": "string", "detail": "string"}],
  "caveats":         ["string"]
}
```
`evidence` cita un numero (dal digest) o una breve citazione (dal campione). La validazione coerce a questa forma (campi mancanti → stringa vuota / lista vuota), così l'UI non si rompe mai.

### 2.4 Persistenza — `backend/app/models/ai_insight.py`
`AiInsight(id, project_id FK unique, filters JSON, content JSON, created_at, updated_at)` — **un record per progetto** (ultimo insight), upsert alla generazione. `filters` = i filtri usati; `content` = lo schema §2.3. Tipi portabili (`JSON`, non `JSONB`).

---

## 3. Export — `backend/app/exports/`
- `csv.py`: `mentions_csv(rows: list[dict]) -> bytes` — CSV del dataset normalizzato (colonne canoniche in ordine stabile; valori `None` → cella vuota).
- `excel.py`: `mentions_workbook(rows: list[dict], summary: dict, indices: dict) -> bytes` — workbook **openpyxl** con:
  - foglio **"Mentions"**: una riga per mention, colonne canoniche;
  - foglio **"Summary"**: totali (mentions/reach/engagement), breakdown sentiment, breakdown canali, trend giornaliero, e i due indici (valore + coverage). Layout a righe etichettate, leggibile.
- Puri (bytes in output), testabili rileggendo l'xlsx con openpyxl.

---

## 4. Backend (API) — `backend/app/api/output.py`
Tutti gli endpoint validano il progetto (404) e accettano i filtri `from`/`to`/`channel` (riuso di `_fetch_rows`, `_get_or_seed_config`, `summarize`, indici da M3 — esposti/condivisi senza duplicazione).

- `POST /projects/{id}/insight?from=&to=&channel=` → costruisce il digest, chiama `InsightGenerator.generate`, **upsert** `AiInsight`, ritorna `{content, filters, created_at}`. Se nessuna mention → ritorna un insight "vuoto" con `caveats:["nessun dato per i filtri"]`, **senza** chiamare l'LLM.
- `GET /projects/{id}/insight` → l'ultimo insight persistito (`{content, filters, created_at}`) o `null` (204/`null`).
- `GET /projects/{id}/export.csv?from=&to=&channel=` → `text/csv`, `Content-Disposition: attachment; filename="<project>-mentions.csv"`.
- `GET /projects/{id}/export.xlsx?from=&to=&channel=` → `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, attachment.
- Migration additiva per `ai_insights`.

---

## 5. Frontend
- **Sollevamento filtri**: lo stato `filters` (oggi in `Dashboard.tsx`) sale a `App.tsx`; `Dashboard` lo riceve via props (`filters`, `onFilters`). Sia Dashboard sia Report mostrano la stessa barra `Filters` legata allo stesso stato → "rispetta i filtri correnti" è reale.
- **Terzo tab "Report"** (in `App.tsx`, accanto a Dati/Dashboard).
- `components/report/Report.tsx` — orchestratore: barra Filters + pannello Insight + pannello Export.
- `components/report/InsightPanel.tsx` — al mount fa `GET /insight` (mostra l'ultimo); bottone **"Genera/Rigenera"** → `POST /insight` (spinner) → rende `summary`, `themes`, `anomalies`, `recommendations`, `caveats` (ogni voce con la sua `evidence`); mostra i filtri con cui è stato generato + timestamp.
- `components/report/ExportPanel.tsx` — bottoni **"Esporta Excel"** / **"Esporta CSV"** che aprono l'URL di download con i filtri correnti (link/`window.open` o fetch→blob→download).
- `api.ts`: `getInsight`, `generateInsight`, `exportUrl(projectId, kind, filters)` + tipi `Insight`, `InsightContent`.

---

## 6. Gestione errori / edge case
- **Nessuna mention nel range** → insight "vuoto" con caveat; export genera comunque un file con dataset vuoto e summary a zero; nessuna chiamata LLM.
- **LLM non disponibile/errore/timeout** → `POST /insight` ritorna 502/errore con messaggio chiaro; l'UI mostra l'errore senza crash; l'ultimo insight persistito resta visibile.
- **JSON malformato dal modello** → parse difensivo (estrazione `{...}`, coercizione allo schema); se irrecuperabile, errore gestito.
- **Copertura sentiment bassa / fallback indici** → riportati nei `caveats` dell'insight e nel foglio Summary.

---

## 7. Config & dipendenze
- **Riusa** il layer LLM e `LLM_MODEL` di M2 (nessuna nuova config LLM; chiavi provider già nel `.env`). Insight LLM **mockato nei test**.
- Nuove dipendenze backend: **`openpyxl`** (Excel). CSV via stdlib.

---

## 8. Struttura file (delta)
```
backend/app/
├── ai/
│   ├── __init__.py
│   ├── digest.py             # build_digest, select_text_sample (puri)
│   └── insight.py            # InsightGenerator (Protocol), Fake, LiteLLM impl, get_insight_generator
├── exports/
│   ├── __init__.py
│   ├── csv.py                # mentions_csv
│   └── excel.py              # mentions_workbook (openpyxl)
├── models/ai_insight.py      # AiInsight
├── schemas/output.py         # InsightOut, InsightContent
├── api/output.py             # POST/GET insight, GET export.csv|xlsx
└── alembic/versions/xxxx_m4_insight.py

frontend/src/
├── components/report/Report.tsx · InsightPanel.tsx · ExportPanel.tsx
├── components/dashboard/Dashboard.tsx   # filters via props (refactor)
├── App.tsx                              # filters sollevati + tab "Report"
└── api.ts                               # insight + export
```

---

## 9. Testing
- **pytest**: `build_digest`/`select_text_sample` (campione: top per reach + per bucket, cap, troncamento); `LiteLLMInsightGenerator` parse/validate con `complete_fn` finto (JSON valido, JSON sporco in markdown, output non-JSON → schema vuoto); API insight (generator finto → POST genera+persiste, GET ritorna l'ultimo, nessuna mention → insight vuoto senza LLM); export (rileggo l'xlsx con openpyxl → fogli "Mentions"/"Summary" e celle attese; CSV header+righe).
- **vitest**: `getInsight`/`generateInsight`/`exportUrl` + un helper di rendering dell'insight.
- **e2e Playwright** (porte ≠ 5173): importa dati → tab **Report** → "Genera insight" → narrativa renderizzata → "Esporta Excel" scarica un .xlsx valido. La parte LLM live solo se è presente una chiave provider; altrimenti generator finto.

---

## 10. Criteri di completamento (Definition of Done)
1. Tab **Report**: "Genera insight" produce un report strutturato (summary/temi/anomalie/raccomandazioni/caveat) ancorato a numeri e citazioni, persistito e ricaricato al rientro.
2. **Export Excel** (Mentions + Summary) e **CSV** scaricabili, coerenti con i filtri correnti.
3. Insight ed export **rispettano i filtri** date/canale condivisi con la Dashboard.
4. LLM **mockato nei test**; nessuna chiamata reale in pytest.
5. Suite **pytest** + **vitest** verdi; **e2e Playwright** verificato; build frontend pulita.
6. Tutto **scoped per `project_id`**, moduli isolati (digest/insight/exports), nessun lock-in single-user.

---

## 11. Self-review (in fase di design)
- **Coerenza con lo spec padre (§8):** AI insight (temi/anomalie/narrazioni/raccomandazioni con numeri a supporto, JSON strutturato) ✅; export Excel/CSV (dataset + summary) ✅. Slide PPTX e ask-your-data ⏭️ prossimi sotto-progetti.
- **Anti-allucinazione:** input = digest numerico pre-calcolato + campione testi; il modello cita evidenze; parse difensivo + caveats. ✅
- **Riuso:** layer LLM (LiteLLM) e analytics M3 riusati senza duplicazione; insight dietro interfaccia mockabile come `MappingSuggester`. ✅
- **Scope:** singolo piano coerente (insight + export); PPTX/ask-your-data esclusi. ✅
- **Ambiguità risolte:** persistenza = ultimo insight per progetto (upsert); ambito = filtri correnti condivisi (filtri sollevati a App); export = Excel 2 fogli + CSV.

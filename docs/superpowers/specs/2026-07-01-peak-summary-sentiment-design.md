# "Cosa si dice" sugli estremi di sentiment — Design

**Data:** 2026-07-01
**Branch:** `peak-summary-sentiment` (off `main` @ ff8243f)

## Goal
Portare la sintesi LLM lazy "Cosa si dice" (oggi sui picchi di **volume**) anche sugli **estremi di sentiment** (settimana più positiva / più negativa) del pannello "Sentiment nel tempo", con un **focus sulla polarità**: spiegare *perché* la settimana è estrema (cosa criticano/apprezzano), non solo "di cosa si parla".

## Contesto (stato attuale)
- Endpoint `GET /projects/{id}/analytics/peak-summary?week_start=…&<filtri>&model?` (`app/api/analytics.py`): `_require_project` → week_start non-ISO→422 → `sql_summary.peak_context(db,project_id,week_start,frm,to,channel,exclude_spam,exclude_duplicates) -> (theme, rows)` → settimana vuota→summary statico (nessun LLM) → `generator.generate(theme=…, mentions=rows, model, db, org_id)`; errore→502. Default model già org-aware (GAP chiuso).
- `app/ai/peak_summary.py`: `PeakSummaryGenerator` Protocol + `LiteLLMPeakSummaryGenerator` (`_build_messages(theme, mentions)` — prompt IT "DI COSA PARLANO … settimana di picco", dedup+cap 60+troncamento 400) + `FakePeakSummaryGenerator` (`"[fake] Sintesi del picco · tema=… · n=…"`) + `get_peak_summary_generator` (DI).
- `peak_context` prende TUTTE le mention della settimana (cap `_THEME_SAMPLE_CAP`) + tema dominante (`_top_theme`); nessun filtro per polarità.
- Frontend: `components/dashboard/VolumePeaks.tsx` contiene il componente **locale** `PeakSays` (bottone "Cosa si dice" → `fetchPeakSummary(projectId, weekStart, filters)` → mostra `summary`; cache per mount, loading, errore→"Sintesi non disponibile"). `SentimentOverTime.tsx` (AreaChart impilato) riceve solo `data`+`extremes` (`SentimentExtremes{positive,negative}` con `{week_start,count,theme}`), mostra 2 `ReferenceDot`, **nessun bottone**. `api.ts::fetchPeakSummary(projectId, weekStart, filters, model?)`. La Dashboard passa già `projectId`+`filters` a VolumePeaks.

## Decisioni (brainstorming)
1. Scope = **B (focus polarità)**: la sintesi sugli estremi di sentiment spiega il *motivo* dell'estremo, filtrando le mention alla polarità e con un prompt variante.
2. Soglie polarità = quelle dei bucket/estremi esistenti: positivo `sentiment > 0.33`, negativo `sentiment < -0.33` (coerenti con `sentiment_extremes`/`conversation_types`).
3. `PeakSays` estratto in un file proprio e riusato; senza `polarity` il comportamento (picchi di volume) resta **identico**.

---

## Componenti

### 1. Backend — prompt variante (`app/ai/peak_summary.py`)
- `_build_messages(theme, mentions, polarity: str | None = None)`: il campionamento (dedup/cap/troncamento) e la `user` line restano invariati; cambia solo il `system`:
  - `polarity is None` → prompt attuale ("…DI COSA PARLANO le conversazioni di questa settimana di picco…").
  - `polarity == "negative"` → "Sei un analista di social/web listening. Spiega in italiano, in 1-2 frasi, **PERCHÉ questa è la settimana con più conversazioni negative**: cosa criticano o lamentano gli utenti. Vai dritto al punto: niente preamboli, niente elenco, niente meta-commenti. Ignora spam e messaggi puramente promozionali. Massimo ~45 parole."
  - `polarity == "positive"` → come sopra ma "…con più conversazioni **positive**: cosa apprezzano o lodano gli utenti."
- `PeakSummaryGenerator.generate`, `LiteLLMPeakSummaryGenerator.generate`, `FakePeakSummaryGenerator.generate` guadagnano `polarity: str | None = None`. LiteLLM lo passa a `_build_messages`. **Fake** lo include nella stringa (`"[fake] Sintesi del picco · tema=… · polarity=… · n=…"`) per rendere i test non tautologici.

### 2. Backend — filtro polarità (`app/metrics/sql_summary.py::peak_context`)
- Firma: `peak_context(db, project_id, week_start, frm, to, channel, exclude_spam=True, exclude_duplicates=True, polarity: str | None = None)`.
- Dopo `rows = _peak_week_rows(...)`: se `polarity` è impostata, filtra in Python: `positive` → `r["sentiment"] is not None and r["sentiment"] > 0.33`; `negative` → `< -0.33`. Se il filtrato è vuoto → `return None, []` (→ summary statico, nessun LLM). Il tema (`_top_theme`) è calcolato sulle righe **filtrate** (il tema che traina quella polarità). Senza `polarity` → invariato (tutte le righe della settimana).

### 3. Backend — endpoint (`app/api/analytics.py::peak_summary`)
- Nuovo `polarity: str | None = Query(None)`. Validazione: se `polarity not in (None, "positive", "negative")` → `HTTPException(422, "polarity deve essere 'positive' o 'negative'")`. Passa `polarity` a `peak_context(...)` e a `generator.generate(..., polarity=polarity)`. Settimana/polarità vuota → summary statico (come oggi). Errore generatore → 502. `_require_project` (404 cross-org) invariato.

### 4. Frontend — `PeakSays` estratto + polarity
- Nuovo `frontend/src/components/dashboard/PeakSays.tsx` = il componente attuale, con prop opzionale `polarity?: "positive" | "negative"` passata a `fetchPeakSummary`. `VolumePeaks.tsx` importa `PeakSays` da lì (rimuove la definizione locale; nessun `polarity` → comportamento identico).
- `api.ts::fetchPeakSummary(projectId, weekStart, filters = {}, model?, polarity?)`: append `&polarity=<value>` quando presente (stesso stile separatore già usato per `model`).

### 5. Frontend — `SentimentOverTime` con i bottoni
- Firma estesa: `SentimentOverTime({ data, extremes, projectId, filters })`. Sotto il grafico, se `extremes`, una riga con **2 card** (mirror di VolumePeaks): "▲ Settimana più positiva {week_start} · Tema {…}" con `PeakSays polarity="positive"`, e "▼ Settimana più negativa {week_start} · Tema {…}" con `PeakSays polarity="negative"`. La Dashboard passa `projectId`+`filters` (già disponibili).

## Data flow
Click su "Cosa si dice" (card sentiment) → `fetchPeakSummary(projectId, weekStart, filters, undefined, polarity)` → endpoint con `polarity` → `peak_context` filtra alle mention di quella polarità + tema trainante → `generate(polarity=…)` con prompt "perché positiva/negativa" → sintesi mirata. I bottoni sui picchi di volume (VolumePeaks) restano senza polarity → invariati.

## Error handling / edge cases
- `polarity` non valido → 422.
- Settimana senza mention di quella polarità (raro per un estremo, ma possibile con filtri stretti) → `peak_context` ritorna `(None, [])` → summary statico "Nessuna conversazione nel periodo." (nessun costo LLM).
- Nessun `sentiment` sulle righe → escluse dal filtro (già gestito da `is not None`).
- Errore generatore/LLM → 502 (come oggi); il default model è org-aware.

## Testing
- **`_build_messages`** (unit puro): `polarity=None` → il system contiene "DI COSA PARLANO"; `"negative"` → contiene "negative"/"criticano"; `"positive"` → "positive"/"apprezzano" (non tautologico: le 3 varianti differiscono).
- **`peak_context`** (integrazione, DB): seed settimana con mix pos/neg; `polarity="negative"` → ritorna solo le righe negative (+ tema calcolato su quelle); `polarity="positive"` → solo positive; polarità senza righe → `(None, [])`; senza `polarity` → tutte le righe (invariato).
- **Endpoint** (Fake via DI): `?polarity=negative` → la sintesi Fake riflette `polarity=negative` (assert su substring); `polarity` invalido → 422; settimana vuota → summary statico senza chiamare il generatore (riusa il pattern del test esistente `CountingFake`); i test peak-summary esistenti (senza polarity) restano verdi.
- **Frontend** `api.test.ts`: `fetchPeakSummary(1,"2026-01-05",{},undefined,"negative")` → URL contiene `polarity=negative`; senza polarity → non lo contiene. NIENTE component-test (no jsdom) → `PeakSays`/`SentimentOverTime` coperti da `npm run build` + smoke live.
- Suite backend intera verde; smoke Postgres non necessario (nessun SQL/GROUP BY nuovo: il filtro polarità è in Python post-fetch).
- **Live smoke** (proj 44): sotto "Sentiment nel tempo", "Cosa si dice" sulla settimana più negativa → sintesi che spiega le critiche; sulla più positiva → gli apprezzamenti; i bottoni sui picchi di volume invariati.

## Scope
**In:** prompt variante per polarità in `peak_summary.py`; filtro polarità in `peak_context`; param `polarity` nell'endpoint; `PeakSays` estratto + prop polarity; `fetchPeakSummary` param; bottoni in `SentimentOverTime` + props dalla Dashboard.
**Fuori:** cambiare i picchi di volume (restano senza polarity); nuovi endpoint; citazioni/keyword nel prompt; caching lato server della sintesi; migrazione (nessuna).

## Open questions
Nessuna (scope B, soglie 0.33, estrazione PeakSays, 2 card sotto il grafico risolti in brainstorming).

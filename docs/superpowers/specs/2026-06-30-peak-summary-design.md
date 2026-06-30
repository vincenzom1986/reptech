# "Cosa si dice nel picco" — sintesi LLM lazy — Design

**Data:** 2026-06-30
**Branch:** `peak-summary` (off `main` @ 5bb839b)

## Goal
Nel pannello Dashboard "Volume nel tempo · picchi rilevati" oggi ogni picco/estremo mostra solo il **tema dominante** (es. "Tema: Colazione"), ma non *di cosa si parla* dentro quelle conversazioni. Aggiungere, **on-demand**, una **mini-sintesi LLM (1-2 frasi)** che spiega di cosa discutono le conversazioni del picco.

## Contesto (stato attuale)
- Backend `insights.detect_peaks` → picchi `{label, week_start, week_end, volume, pct_vs_baseline, top_channel}`; il summary aggiunge `peaks[].top_theme` e `weekly_extremes.{max,min}.{week_start,volume,theme}` (`sql_summary._weekly_extremes`/`_peak_week_rows`/`_top_theme` + `assign_themes`).
- `_peak_week_rows(db, conds, week_start, week_end, limit)`: fetch della settimana del picco (text/sentiment/published_at, cap `_THEME_SAMPLE_CAP=400`, datetime già naive).
- LLM: layer provider-agnostico `app/ingest/ai/llm.py::complete` (modello da `settings.llm_model`, `org_id`/`db` per chiavi per-org); generatori con DI + Fake (pattern `get_insight_generator`→`LiteLLMInsightGenerator`, Protocol `InsightGenerator`, `FakeInsightGenerator`).
- Frontend: `Dashboard.tsx` detiene `filters: AnalyticsFilters`, rende `<VolumePeaks data peaks extremes />`; pattern lazy già usato (`getWordCloud`). `VolumePeaks.tsx` mostra card picchi (A/B/C) + card estremi max/min con il tema.
- Filtri globali (date/canale/sentiment/`exclude_spam`/`exclude_duplicates`) serializzati nella querystring del summary.

## Decisioni (brainstorming)
1. **Contenuto:** mini-sintesi LLM 1-2 frasi (NON citazioni verbatim né keyword).
2. **Quando:** **on-demand** — bottone "Cosa si dice" per card; una chiamata LLM solo al click; Dashboard resta veloce/economica; cache lato frontend per la sessione.
3. **Ambito:** card picchi (A/B/C) **e** card estremi max/min di VolumePeaks.

## Approccio
Endpoint lazy dedicato che, dato `week_start` + i filtri correnti, recupera il campione della settimana, individua il tema dominante e chiede al generatore LLM una sintesi di 1-2 frasi. Nessuna nuova aggregazione con parità pure/SQL (riusa fetch + `assign_themes` esistenti) → ondata leggera. Nessuna chiamata LLM reale nei test (Fake via DI).

---

## Componenti

### 1. Generatore (`backend/app/ai/peak_summary.py`, nuovo)
- `class PeakSummaryGenerator(Protocol)`: `generate(self, *, theme: str | None, mentions: list[dict], model: str | None = None, db=None, org_id=None) -> str`.
- `class LiteLLMPeakSummaryGenerator`: costruisce un prompt vincolato (italiano, **max 1-2 frasi**, "di cosa parlano le conversazioni in questa settimana di picco"; istruzioni anti-divagazione e anti-promo: ignora spam/promo, niente preamboli, niente elenco), passa un campione testuale (i `text` delle mention, troncati e deduplicati grezzamente per non gonfiare il prompt), chiama `complete(prompt, model=model or settings.llm_model, db=db, org_id=org_id)`, ritorna la stringa ripulita (strip). Errori del layer LLM si propagano (gestiti dall'endpoint come 502).
- `class FakePeakSummaryGenerator`: ritorna una stringa deterministica (es. `f"[fake] Sintesi del picco · tema={theme} · n={len(mentions)}"`), nessuna chiamata reale.
- `def get_peak_summary_generator() -> PeakSummaryGenerator: return LiteLLMPeakSummaryGenerator()` (override nei test).

### 2. Endpoint (`backend/app/api/analytics.py`)
`GET /projects/{project_id}/analytics/peak-summary`
- Query params **identici al summary**: `week_start` (str ISO, obbligatorio), `frm`/`to`/`channel`, `exclude_spam` (bool, default true), `exclude_duplicates` (bool, default true), `model` (str | None). (NB: il summary NON ha un filtro `sentiment` — `_summary_where` prende solo project_id/frm/to/channel/exclude_spam/exclude_duplicates.)
- `_require_project(db, project_id, ctx)` (auth/org come gli altri endpoint analytics).
- Valida `week_start`: `date.fromisoformat` → su errore `HTTPException(422)`.
- `conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)` (sql_summary.py:24, stesso helper del summary).
- `week_end = _week_end(week_start)`; `rows = _peak_week_rows(db, conds, week_start, week_end, limit=_THEME_SAMPLE_CAP)`.
- Se `rows` vuoto → ritorna `{"week_start": week_start, "theme": None, "summary": "Nessuna conversazione nel periodo."}` (nessuna chiamata LLM).
- `taxonomy, name_by_id = _load_taxonomy(db, project_id)`; `theme = _top_theme(rows, taxonomy, name_by_id)`.
- Seleziona un sample per il prompt: le mention del tema dominante se disponibili (da `assign_themes`), altrimenti tutte; cap es. 60 testi per contenere il prompt.
- `summary = generator.generate(theme=theme, mentions=sample, model=model, db=db, org_id=ctx.org_id)`.
- Ritorna `{"week_start": week_start, "theme": theme, "summary": summary}` (datetime non presenti nel payload; se mai, naive).
- `generator: PeakSummaryGenerator = Depends(get_peak_summary_generator)`.

### 3. Frontend
- `frontend/src/api.ts`: tipo `PeakSummary { week_start: string; theme: string | null; summary: string }` + `fetchPeakSummary(projectId, weekStart, filters: AnalyticsFilters, model?: string): Promise<PeakSummary>` (riusa la stessa serializzazione filtri del summary — date/canale/exclude flags — + `week_start`).
- `VolumePeaks.tsx`: accetta nuove props `projectId: number` e `filters: AnalyticsFilters`. In ogni card (picco e estremo) un bottone **"Cosa si dice"**:
  - stato locale `Map<string /*week_start*/, {loading: boolean; text?: string; error?: boolean}>`.
  - al click: se già in cache mostra; altrimenti `loading`, chiama `fetchPeakSummary`, salva il testo (o `error`), mostra spinner→frase sotto la riga del tema. Errore → messaggio breve "Sintesi non disponibile".
- `Dashboard.tsx`: passa `projectId={projectId} filters={filters}` a `<VolumePeaks>`.

## Data flow
click "Cosa si dice" su card(week_start) → `GET peak-summary?week_start&<filtri>` → `_require_project` → `conds` → `_peak_week_rows` (campione) → `_top_theme` + sample tema → `generator.generate` (LLM) → `{week_start, theme, summary}` → card (cache in stato).

## Error handling / edge cases
- `week_start` non ISO → 422.
- Settimana senza mention (dopo i filtri) → summary statico "Nessuna conversazione nel periodo.", nessun costo LLM.
- Errore del layer LLM (modello sconosciuto, chiave assente, timeout) → 502 (come `/insight`); frontend mostra "Sintesi non disponibile".
- Filtri rispettati (la sintesi riguarda esattamente la finestra/filtri correnti).

## Testing
- Backend (`test_peak_summary_api.py`): override `get_peak_summary_generator` con `FakePeakSummaryGenerator`.
  - 200 + struttura `{week_start, theme, summary}` su una settimana con dati seed; `summary` = quella fake (non tautologico: verifica che `theme`/`n` riflettano i dati seed).
  - filtri: una mention fuori finestra/canale non entra nel sample (settimana giusta).
  - edge: settimana vuota → summary statico, e il Fake **non** viene invocato (es. Fake che alza se chiamato, oppure conteggio call).
  - `week_start` invalido → 422.
  - generatore che solleva → 502 (Fake "boom").
  - cross-org: progetto di altra org → 404 (via `_require_project`).
- Frontend (`VolumePeaks.test.tsx`): click → stato loading → testo; secondo click usa cache (mock `fetchPeakSummary` chiamato una volta); errore → messaggio.
- Smoke Postgres reale obbligatorio: l'endpoint fa una query con `conds`+range datetime → verifica Postgres-safe (no GROUP BY nuovo; datetime naive nel fetch già garantito).
- Nessuna chiamata LLM reale nei test.

## Scope
**In:** generatore `peak_summary` (+Fake+DI); endpoint lazy `peak-summary`; bottone "Cosa si dice" nelle card picchi/estremi di VolumePeaks + threading filtri da Dashboard.
**Rimandato:** estremi-sentiment (pannello SentimentOverTime, follow-up); cache persistente in DB; selettore modello dedicato in UI (uso il default `settings.llm_model`; `?model=` resta passabile via API); citazioni verbatim / keyword del picco (scartati a favore della sintesi).

## Open questions
Nessuna (contenuto, timing, ambito risolti in brainstorming).

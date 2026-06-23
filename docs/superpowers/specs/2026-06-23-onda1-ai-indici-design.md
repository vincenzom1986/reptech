# Research.Insight — Onda 1: scelta modello insight + indici con trend

- **Data:** 2026-06-23
- **Stato:** Approvato (brainstorming con l'utente)
- **Milestone:** Onda "AI & indici" — (#1) scelta del modello LLM per gli insight; (#2) indici Visibilità/Impatto con trend (delta vs periodo precedente).
- **Base di partenza:** branch `onda1-ai-indici` (off `main` @4cc9a59 = M1–M4 + D1 + D2 + cut-2).

---

## 1. Obiettivo e confini

### 1.1 Obiettivo
Due miglioramenti richiesti dall'utente: poter **scegliere il modello LLM** che genera gli insight (qualità vs costo, con libertà di aggiungere modelli, inclusi gratuiti), e mostrare gli **indici proprietari con trend** (variazione rispetto al periodo precedente), per rispondere a "sta migliorando o peggiorando?".

### 1.2 In scope
1. **Scelta modello insight:** lista curata a fasce (top / economici / gratuiti) filtrata per chiavi provider disponibili, **default dall'env**, con opzione **"Altro…"** a campo libero (qualsiasi id LiteLLM). Backend non restringe a whitelist.
2. **Indici con trend:** `GET /analytics/indices` calcola e ritorna il **delta in punti** di ciascun indice rispetto alla finestra precedente di pari durata; `IndexCard` mostra un badge ↑/↓ e ingrandisce la sparkline in un grafico trend (assi + tooltip).

### 1.3 Fuori scope
- Persistenza del modello scelto (è **per-richiesta**; default dall'env). Confronti multi-periodo avanzati, A/B di modelli, streaming. Onda 2 (intelligenza tematica). Tuning a11y/SQL/code-split (rimandati).

### 1.4 Vincoli
- Backend + frontend, **nessuna nuova tabella/migrazione**. Riusa il layer LLM esistente (`app/ingest/ai/llm.py` `complete(model=...)` già pronto) e gli indici esistenti (`app/metrics/indices.py`).
- **Nessuna chiamata LLM reale nei test** (generatore mockato via `get_insight_generator` override in conftest).
- Primitivi design system (shadcn, token Violet, alias `@/`). TS strict; vitest + build verdi; backend pytest verde.

---

## 2. Architettura
- **Backend:**
  - `app/ai/insight.py`: `InsightGenerator.generate(digest, model=None)` (Protocol esteso); `LiteLLMInsightGenerator.generate` passa `model` a `complete(model=...)`; `FakeInsightGenerator.generate` accetta e ignora `model`.
  - `app/ai/models.py` (nuovo): `CURATED_MODELS` (lista costante a fasce) + `available_models()` (filtra per env key del provider).
  - `app/api/output.py`: `generate_insight` accetta `?model=` e lo passa al generatore; nuovo `GET /ai/models`.
  - `app/api/analytics.py`: `analytics_indices` esteso con il calcolo del delta vs finestra precedente; helper puro `previous_window` in `app/metrics/insights.py`.
- **Frontend:**
  - `api.ts`: tipi `AiModel`/`AiModelsResponse`; `getAiModels()`; `generateInsight(projectId, filters, model?)`; `IndicesResult.*.delta`.
  - `components/report/InsightPanel.tsx`: selettore modello (fasce + "Altro…") accanto a "Genera".
  - `components/dashboard/IndexCard.tsx`: prop `delta`, badge ↑/↓ colorato, grafico trend ingrandito; `Dashboard.tsx` passa il delta.
  - `lib/deltaFormat.ts` (+ test): formattazione del delta.

---

## 3. #1 — Scelta del modello LLM

### 3.1 Lista curata (backend, `app/ai/models.py`)
```
CURATED_MODELS = [
  {id:"anthropic/claude-opus-4-8",            label:"Opus 4.8 · risultati migliori",   tier:"top",      provider:"anthropic"},
  {id:"openai/gpt-4o",                        label:"GPT-4o · alta qualità",            tier:"top",      provider:"openai"},
  {id:"anthropic/claude-sonnet-4-6",          label:"Sonnet 4.6 · bilanciato",          tier:"balanced", provider:"anthropic"},
  {id:"anthropic/claude-haiku-4-5-20251001",  label:"Haiku 4.5 · veloce/economico",     tier:"cheap",    provider:"anthropic"},
  {id:"openai/gpt-4o-mini",                   label:"GPT-4o mini · economico",          tier:"cheap",    provider:"openai"},
  {id:"openrouter/deepseek/deepseek-chat:free", label:"DeepSeek (gratis) · OpenRouter", tier:"free",     provider:"openrouter"},
]
PROVIDER_ENV = {anthropic:"ANTHROPIC_API_KEY", openai:"OPENAI_API_KEY", openrouter:"OPENROUTER_API_KEY"}
available_models() -> [m for m in CURATED_MODELS if os.environ.get(PROVIDER_ENV[m.provider])]
```
La lista è una **costante facilmente estendibile** (basta aggiungere una riga); gli id gratuiti OpenRouter sono punti di partenza da verificare/estendere su openrouter.

### 3.2 Endpoint
- `GET /ai/models` → `{ "default": settings.llm_model, "models": available_models() }`. Nessun parametro. Se nessuna chiave è presente, `models` è `[]` (il frontend offre solo "Altro…").
- `POST /projects/{id}/insight?model=<id>`: se `model` è presente e non vuoto, viene passato a `generator.generate(digest, model=model)`. **Nessuna whitelist** lato server: un id sconosciuto/non disponibile fa fallire la generazione e ricade nel 502 esistente (gestione errore già presente). Se `model` assente → default dell'env (comportamento attuale).

### 3.3 Frontend
- `getAiModels(): Promise<{default:string, models:AiModel[]}>`; `generateInsight(projectId, filters, model?)` aggiunge `model` alla query (omesso se vuoto).
- `InsightPanel`: carica i modelli on-mount; un `<select>` raggruppato per fascia (`<optgroup>` "Migliori"/"Economici"/"Gratuiti") + voce **"Altro…"**; scegliendo "Altro…" appare un `<input>` per l'id libero. Stato `model` inizializzato a `default` se presente tra i modelli, altrimenti il primo disponibile, altrimenti "" (Altro). "Genera"/"Rigenera" passa `model` (o l'id libero) a `generateInsight`. Se la generazione fallisce, resta il messaggio d'errore esistente.

---

## 4. #2 — Indici con trend (delta vs periodo precedente)

### 4.1 Finestra e delta (backend)
- Helper puro `previous_window(start_iso: str, end_iso: str) -> tuple[str,str]` in `app/metrics/insights.py`: data la finestra `[start,end]` (inclusiva), ritorna la finestra precedente di **pari durata** immediatamente prima: `prev_end = start-1g`, `prev_start = prev_end-(durata-1)g`.
- `analytics_indices`: dopo aver calcolato gli indici correnti, determina la finestra effettiva — `from/to` se passati, altrimenti `min/max` della parte data di `published_at` sulle righe correnti. Se entrambi presenti, calcola `previous_window`, fa un secondo `_fetch_rows` su quella finestra (stesso `channel`), e se ci sono righe precedenti calcola gli indici su di esse:
  - `visibility.delta = round(visibility.value − prev_visibility.value, 1)`
  - `reputational_impact.delta = round(reputational.value − prev_reputational.value, 1)`
  - Se non c'è finestra/righe precedenti → `delta = null`.
- **Nota di metodo:** la Visibilità è 0–100 **min-max relativo nel periodo**, quindi il suo delta è un **indicatore direzionale** (ogni periodo normalizzato sul proprio intervallo); l'Impatto Reputazionale (sentiment) è un confronto più assoluto. Scelta accettata dall'utente; delta in **punti** (non %).

### 4.2 Frontend
- `IndicesResult.visibility` e `.reputational_impact` guadagnano `delta: number | null`.
- `IndexCard` prop `delta?: number | null`: se non null, badge accanto al valore — `↑ +X.X` (verde) se `>0`, `↓ X.X` (rosso) se `<0`, `=` (grigio) se `0`. Per **entrambi** gli indici "su = miglioramento" (verde). La sparkline diventa un grafico trend più alto (`h-32`) con `XAxis` (date) ridotto, `YAxis` nascosto/ridotto e `Tooltip`, linea in `hsl(var(--chart))`.
- `lib/deltaFormat.ts`: `deltaLabel(d: number|null) -> {text:string, tone:"up"|"down"|"flat"} | null` (puro, testato).
- `Dashboard.tsx`: passa `delta={indices.visibility.delta}` e `delta={indices.reputational_impact.delta}` alle due `IndexCard`.

---

## 5. Gestione errori / edge
- Modello: id non valido / provider senza chiave → fallback al 502 esistente con messaggio chiaro nel tab Report. `/ai/models` non fallisce mai (ritorna lista eventualmente vuota).
- Delta: nessun periodo precedente (nessun dato prima, o filtro che non lascia storia) → `delta=null` → la card non mostra il badge. `prev.value` può essere 0 → si usa la differenza in punti (no divisione).
- Nessun cambiamento ai dati/flussi esistenti oltre a quanto sopra.

## 6. Testing
- **Backend `pytest`** (SQLite, generatore mockato):
  - `LiteLLMInsightGenerator.generate(digest, model="x")` passa `model` alla `complete` (fake `complete_fn` che registra il model).
  - `GET /ai/models`: con env key fittizia presente ritorna i modelli del provider; senza, lista vuota; `default` = settings.llm_model. (Si manipola `os.environ` nel test.)
  - `POST /insight?model=...`: il conftest fa override di `get_insight_generator` con un fake che **registra il `model`** ricevuto in `generate(digest, model=...)`; il test asserisce che l'endpoint lo abbia inoltrato. Senza `model`, il fake riceve `model=None` (comportamento invariato).
  - `previous_window` (puro): finestra precedente corretta. `analytics_indices`: con dati su due finestre consecutive ritorna `delta` non-null coerente col segno; con dati in un solo periodo ritorna `delta=null`.
- **Frontend `vitest`:** `deltaLabel` (puro); `getAiModels`/`generateInsight(model)` (URL con `?model=`). Suite esistente verde.
- **Build:** `npm run build` pulito. **e2e Playwright (≠5173):** nel Report il selettore modello mostra le fasce + "Altro…"; nella Dashboard le card indici mostrano il badge delta (su un progetto con due periodi di dati) e il grafico trend. Screenshot.

## 7. Criteri di completamento (DoD)
1. `/ai/models` ritorna lista a fasce filtrata per chiave + default; `POST /insight?model=` passa il modello; "Altro…" libero funziona.
2. `/analytics/indices` ritorna `delta` per i due indici (null senza periodo precedente); `IndexCard` mostra badge + grafico trend.
3. Backend pytest verde (con i nuovi test, nessuna chiamata LLM reale); vitest + build verdi.
4. e2e verificata con screenshot.

## 8. Self-review (in fase di design)
- **Scope:** due feature coese (insight model + indici trend), nessuna nuova tabella, riuso di `complete(model=)` e degli indici. Onda 2 fuori. ✅
- **Libertà modelli:** lista curata a fasce **+ campo libero** + nessuna whitelist server → l'utente può usare qualsiasi modello, inclusi gratuiti. ✅
- **Rischi:** id dei modelli gratuiti OpenRouter possono cambiare → mitigato da costante estendibile + "Altro…". Delta di Visibilità su normalizzazione relativa → documentato come indicatore direzionale. Doppio `_fetch_rows` su `/analytics/indices` (finestra corrente + precedente) → costo accettabile (righe leggere dopo il fix D2; il periodo precedente è una sola query aggiuntiva).
- **Ambiguità risolte:** delta in punti; modello per-richiesta; default dall'env; fasce top/economici/gratuiti.

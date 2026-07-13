# Executive summary LLM — pannello Dashboard — Design

**Data:** 2026-07-13
**Branch:** `executive-summary` (off `main` @ f2d441e)
**Contesto:** 3ª e ultima ondata della serie "Insight Dashboard" (① momentum ✅, ② entità ✅). Un **executive summary generato via LLM** in cima alla Dashboard: un testo breve che sintetizza *ciò che l'utente già vede* (momentum, picchi, indici, sentiment, top temi/canali) in un headline + punti chiave. Chiude la serie.

## Goal
Pannello **lazy** in cima alla Dashboard (**sopra gli indici**) con un bottone "Genera riepilogo" → l'LLM riceve i **segnali già calcolati in modo deterministico** dai pannelli esistenti (non i testi grezzi) e produce `{headline, bullets}`. Rispetta **tutti** i filtri Dashboard (from/to/canale/brand/exclude_spam/exclude_duplicates). Distinto dall'insight del tab Report (che parte da un campione di testi grezzi via `build_digest`, è persistito, ha filtri più poveri). Nessuna migrazione, nessuna nuova dipendenza.

## Vincolo di prima classe: VELOCITÀ
La feature non deve MAI rallentare la Dashboard:
- **Lazy dietro bottone** → non tocca il primo paint (l'LLM è lento).
- **Assemblaggio = riuso dei pannelli GIÀ cachati** (`_cached_summary`/`_cached_momentum`/`_cached_indices`) → zero ricalcolo, parità con ciò che è a schermo.
- **Cache dedicata in-memory** → rigenerazioni con stessi input istantanee e **gratis** (nessuna ri-fatturazione LLM).
- **Entità escluse dal v1** apposta: `entity_breakdown` è uno scan pesante sul testo; includerlo lo farebbe pagare a ogni riepilogo. L'unica latenza reale è la singola chiamata LLM, ed è on-demand.

## Contesto (infra esistente da riusare)
- **Pattern endpoint LLM lazy** = `peak-summary` (`analytics.py` @ `peak_summary`, riga ~544): DI del generator (`Depends(get_peak_summary_generator)`), `_require_project` (404 cross-org), validazione filtri **prima** di DB/LLM, dati vuoti → statico **senza** chiamare l'LLM, `except NoProviderConfiguredError: raise` **prima** di `except Exception → 502`.
- **Pattern generator** = `app/ai/peak_summary.py`: `Protocol` + `LiteLLM…Generator` + `Fake…Generator` + `get_…_generator` (DI). `complete(messages, model=…, db=…, org_id=…)` da `app/ingest/ai/llm.py`.
- **Default model org-aware** = `resolve_default_model(db, org_id)` (in `app/ai/models.py`); quando `model is None` e `db`+`org_id` presenti, `complete()` lo risolve dal provider dell'org; org senza provider → `NoProviderConfiguredError` → handler globale in `main.py` → **409**.
- **Coercizione difensiva** = `app/ai/insight.py::_coerce` / `_JSON_BLOCK` (JSON storto → struttura vuota, mai crash).
- **Pannelli cachati** (già filtro-aware, `_panel_cache_key` con `data_ver`/`tax_ver`/`config_hash`):
  - `_cached_summary(db, pid, config, frm, to, channel, exclude_spam, exclude_duplicates, brand, lite)` → `channel_breakdown` (con sentiment pos/neu/neg), `peaks` (con tema), `weekly_extremes` (con tema), `sentiment_extremes` (con tema), `themes`/top temi, totali/`sentiment_breakdown`.
  - `_cached_momentum(...)` → `{kpis:[{key,label,kind,current,previous,delta}], movers:{rising,falling}, needs_generation}`.
  - `_cached_indices(...)` → `visibility {value, delta}`, `reputational_impact {value, delta, coverage}`.
- **Cache LRU** = `app/metrics/graph_cache.py` (classe `LruCache`, istanze `panels`/`brand_ids`/`graph`); `_panel_cache_key(db, endpoint, pid, config, *extra)`.
- **`_resolve_brand_ids(db, pid, brand)`** → id-list (brand ignoto → 422); `None` inerte.
- Frontend serie: `WhatsChanging.tsx` (bottone lazy, `Card`, stato `data|loading|error`, cache per-mount) è il modello UI.

## Decisioni (brainstorming — approvate)
1. **Input** = sintesi dei pannelli già calcolati (NON i testi grezzi). Parità con ciò che si vede.
2. **Formato** = headline (1 frase) + 4-6 bullet ancorati ai segnali.
3. **Generazione** = lazy on-demand + cache in-memory dedicata; **non** persistito (perso al riavvio → si rigenera al click).
4. **Posizione** = in cima alla Dashboard, **sopra gli indici**.
5. **Entità escluse** dal v1 (perf). **Nessun selettore modello** nella UI (default org; `?model=` accettato per il futuro).
6. `needs_generation` (tassonomia assente) → si omettono i segnali con etichetta-tema e si genera comunque; hint nel frontend.

---

## Componenti

### 1. Backend — pura `compress_signals` (`app/metrics/exec_signals.py`, NUOVO)
Funzione **pura** (nessun DB): prende gli output-pannello già calcolati e produce il digest compatto da passare all'LLM. Isolata → testabile senza DB/LLM.

```python
def compress_signals(*, filters: dict, summary: dict, momentum: dict, indices: dict) -> dict:
    """Comprime gli output dei pannelli Dashboard in un digest compatto per l'LLM.
    Tutti i numeri provengono dai pannelli (parità con lo schermo); nessun ricalcolo.
    Robusto a chiavi mancanti (needs_generation, filtri senza periodo)."""
    # window: filters (from/to/channel/brand/exclude_spam/exclude_duplicates) — solo contesto
    # totals: mentions, interactions (da summary.sentiment_breakdown/temp o da momentum.kpis)
    # sentiment_split: {positive_pct, neutral_pct, negative_pct}
    # momentum: kpis (con delta) + movers rising/falling top 3 (name, delta_volume_pct, volume)
    #           → i movers SONO il segnale-tema (NIENTE chiamata a _cached_themes: evita scan a freddo)
    # indices: visibility {value, delta}, reputational {value, delta, coverage}
    # peaks: volume {week, theme} (da weekly_extremes.max),
    #        sentiment_positive {week, theme}, sentiment_negative {week, theme} (da sentiment_extremes)
    #        NB: nessun interaction_peak (non è nella summary → eviterebbe una fetch pesante extra)
    # top_channels: top 5 {channel, volume, sentiment {pos,neu,neg}}
    ...
```
Le chiavi esatte dei pannelli le verifica l'implementer leggendo `sql_summary`/`insights`/gli endpoint; il digest usa `.get(...)` difensivo e salta i blocchi mancanti (es. `needs_generation` → niente `movers`; `weekly_extremes`/`sentiment_extremes` None → niente `peak.theme`).

### 2. Backend — generator (`app/ai/executive_summary.py`, NUOVO)
Mirror di `peak_summary.py`:
```python
class ExecutiveSummaryGenerator(Protocol):
    def generate(self, signals: dict, *, model: str | None = None,
                 db: "Session | None" = None, org_id: int | None = None) -> dict: ...

class LiteLLMExecutiveSummaryGenerator:
    # _build_messages(signals) → prompt IT
    # generate(...) → complete(messages, model=model, db=db, org_id=org_id) → _parse (JSON block + _coerce)

class FakeExecutiveSummaryGenerator:      # per i test (nessuna chiamata reale)
    def __init__(self, result): ...
    def generate(self, signals, **kw): return _coerce(self._result)

def get_executive_summary_generator() -> ExecutiveSummaryGenerator:  # DI
    return LiteLLMExecutiveSummaryGenerator()
```
**Schema output** (coercito difensivamente): `{"headline": str, "bullets": [str, …]}`. `_coerce`: `headline` → `str(... or "")`; `bullets` → lista di stringhe (cap ~8, scarta vuote); JSON assente/storto → `{"headline": "", "bullets": []}`.

**Prompt** (IT, anti-invenzione):
> Sei un analista di social listening. Scrivi un **executive summary** in ITALIANO basato **ESCLUSIVAMENTE** sui segnali forniti (metriche pre-calcolate della dashboard). **NON inventare numeri** e non aggiungere dati non presenti. Produci **1 headline** (una frase, la sintesi principale) e **4-6 bullet**, ciascuno ancorato a un segnale (volume/momentum, sentiment, un picco, un indice, un tema, un canale). Conciso, adatto a un dirigente. Rispondi **SOLO** con JSON: `{"headline": "...", "bullets": ["...", ...]}`.
> Segnali JSON: `{json.dumps(signals, ensure_ascii=False, default=str)}`

### 3. Backend — endpoint (`analytics.py`)
`_cached_executive_summary(...)` + rotta lazy, accanto a momentum/entities:
```python
def _cached_executive_summary(db, project_id, config, frm, to, channel,
                              exclude_spam, exclude_duplicates, brand, model, generator, org_id) -> dict:
    key = _panel_cache_key(db, "exec-summary", project_id, config,
                           frm, to, channel, exclude_spam, exclude_duplicates, brand, model)
    cached = graph_cache.exec_summary.get(key)      # NUOVA istanza LruCache dedicata
    if cached is not None:
        return {**cached}
    # riusa i pannelli cachati (niente ricalcolo):
    summary  = _cached_summary(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand, lite=False)
    momentum = _cached_momentum(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand)
    indices  = _cached_indices(db, project_id, config, frm, to, channel, exclude_spam, exclude_duplicates, brand)
    filters  = {"from": frm, "to": to, "channel": channel, "brand": brand,
                "exclude_spam": exclude_spam, "exclude_duplicates": exclude_duplicates}
    signals  = compress_signals(filters=filters, summary=summary, momentum=momentum, indices=indices)
    needs_generation = bool(momentum.get("needs_generation"))
    if not signals_have_data(signals):              # totali a zero → nessun dato
        result = {"headline": "Nessun dato per i filtri selezionati.", "bullets": [], "needs_generation": needs_generation}
        graph_cache.exec_summary.put(key, result); return {**result}
    out = generator.generate(signals, model=model, db=db, org_id=org_id)   # può sollevare NoProviderConfiguredError / errore LLM
    result = {"headline": out["headline"], "bullets": out["bullets"], "needs_generation": needs_generation}
    if not out["headline"] and not out["bullets"]:   # LLM ha risposto ma coerce=vuoto (garbage) → NON cachare (permette retry)
        raise HTTPException(status_code=502, detail="Generazione riepilogo non riuscita (risposta LLM non valida).")
    graph_cache.exec_summary.put(key, result); return {**result}

@router.get("/projects/{project_id}/analytics/executive-summary")
def analytics_executive_summary(project_id, from, to, channel,
        exclude_spam=True, exclude_duplicates=True, brand=None, model=None,
        db, generator=Depends(get_executive_summary_generator), ctx=Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    config = _get_or_seed_config(db, project_id).config
    try:
        return _cached_executive_summary(db, project_id, config, from, to, channel,
                                         exclude_spam, exclude_duplicates, brand, model, generator, ctx.org_id)
    except NoProviderConfiguredError:
        raise                                        # → 409 (handler globale)
    except HTTPException:
        raise                                        # 422 brand ignoto da _resolve_brand_ids
    except Exception:
        raise HTTPException(status_code=502, detail="Generazione riepilogo non riuscita (LLM non disponibile o errore).")
```
Note:
- **Empty → statico, niente LLM** (cachato: evita di ri-chiamare l'LLM su finestre vuote). `NoProviderConfiguredError`/errore LLM **non** vengono cachati (sollevati prima del `put`).
- **Brand ignoto → 422**: `_resolve_brand_ids` è già invocato dentro i `_cached_*`; l'`HTTPException` risale intatto.
- **Cache non-LLM già invalidata** dalla chiave (data/tax/config-ver). A fine job sentiment aggiungere `graph_cache.exec_summary.clear()` accanto agli altri clear (mutazione in-place count-invariante).

### 4. Backend — cache (`app/metrics/graph_cache.py`)
Nuova istanza `exec_summary = LruCache(maxsize=32)` (accanto a `panels`/`brand_ids`/`graph`). Il fixture `client` di conftest la pulisce con le altre (DB freschi riusano pid → evitare inquinamento cross-test).

### 5. Frontend — `ExecutiveSummary.tsx` (`components/dashboard/`, NUOVO)
Modello `WhatsChanging.tsx`. `Card` in cima alla Dashboard **sopra gli indici**. Bottone "Genera riepilogo" → `fetchExecutiveSummary(projectId, filters)`; render: **headline** in grande/bold + lista bullet (`•`); bottone "Rigenera"; stato `error` → "Riepilogo non disponibile."; hint se `needs_generation` ("Genera la tassonomia (tab Temi) per un riepilogo più ricco."). Cache per-mount via `useState` (come momentum). `props: { projectId, filters }`.

### 6. Frontend — `api.ts`
```ts
export interface ExecutiveSummary { headline: string; bullets: string[]; needs_generation: boolean }
export function fetchExecutiveSummary(projectId: number, filters: AnalyticsFilters, model?: string): Promise<ExecutiveSummary>
```
Costruzione query = come `fetchMomentum` (from/to/channel/exclude_spam/exclude_duplicates/brand) + `model?`.

### 7. Frontend — `Dashboard.tsx`
Montare `<ExecutiveSummary projectId={projectId} filters={filters} />` come **primo** blocco, sopra la riga degli indici/KPI.

---

## Error handling / edge cases
- **Dati vuoti** (finestra/brand a zero) → headline statico, `bullets: []`, **nessuna chiamata LLM** (cachato).
- **Org senza provider LLM** → `NoProviderConfiguredError` → 409 (messaggio "aggiungi una chiave in Impostazioni").
- **Errore LLM** (eccezione di `complete()`) → 502. **JSON storto/illeggibile**: il generator coerce mai crasha (→ `{headline:"",bullets:[]}`), ma l'endpoint tratta un coerce **completamente vuoto** (headline e bullets vuoti) come 502 e **non lo cacha** → l'utente può rigenerare.
- **Brand ignoto** → 422 (da `_resolve_brand_ids`).
- **Tassonomia assente** → `needs_generation:true`, segnali tema omessi, riepilogo comunque generato su volume/sentiment/indici/canali.
- **Senza filtro periodo** → i delta momentum sono `None` (finestra precedente vuota, come oggi): il prompt/`compress_signals` passa i delta così come sono; l'LLM li ignora se assenti. Nessun numero inventato.
- **Riavvio backend** → cache persa; il click rigenera.

## Testing
- **`compress_signals` (unit, pura):** da output-pannello di esempio (summary+momentum+indices sintetici) → digest con le chiavi attese; robustezza a `needs_generation` (movers vuoti), a `weekly_extremes`/`sentiment_extremes` None (peaks None), a filtri senza periodo (delta None), a dati vuoti (`signals_have_data` False).
- **`_coerce`/`_parse` (unit):** JSON valido → `{headline,bullets}`; JSON storto/assente → vuoto; `bullets` non-lista → `[]`; voci non-stringa → stringificate/scartate.
- **Endpoint (con `FakeExecutiveSummaryGenerator` via DI, nessun LLM reale):**
  - happy path → `{headline, bullets, needs_generation}`;
  - **empty** (progetto/finestra vuoti) → statico, **generator NON chiamato** (spy);
  - **no-provider** → 409 end-to-end (come `test_default_model`: `resolve_default_model` sarebbe usato dal generator reale; qui verifichiamo la propagazione — usare il generator LiteLLM reale che chiama `resolve_default_model` prima di litellm, nessuna rete, oppure un Fake che rilancia `NoProviderConfiguredError`);
  - **cache-hit** → 2ª chiamata con stessi input → generator chiamato **una** volta (spy);
  - **coerce vuoto** (Fake che ritorna `{headline:"",bullets:[]}`) → 502 e **non** cachato (retry rigenera → generator richiamato);
  - **brand ignoto** → 422;
  - **needs_generation** (senza tassonomia) → `needs_generation:true`, segnali tema assenti nel digest.
- **Frontend:** `fetchExecutiveSummary` in `api.test.ts` (URL+query corretti). **Niente component-test** (no jsdom/testing-library).
- **Suite intera + smoke Postgres** (i `_cached_*` toccano PG reale). **Smoke live** proj 50 (77k): genera → verifica ancoraggio ai numeri reali (headline+bullet coerenti con Dashboard) → cache-hit gratis → toggle brand ADM → riepilogo brand-scoped.

## Scope
**In:** `compress_signals` pura + `signals_have_data` · generator `executive_summary.py` (Protocol/LiteLLM/Fake/DI) · endpoint lazy `GET /analytics/executive-summary` (riuso `_cached_*`, cache dedicata, 409/422/502/empty-statico) · istanza `graph_cache.exec_summary` + clear conftest + clear a fine job sentiment · frontend `ExecutiveSummary.tsx` + `fetchExecutiveSummary` + montaggio Dashboard sopra gli indici · test backend/frontend + smoke Postgres + smoke live.
**Fuori (rimandati):** entità (hashtag/@) nei segnali; selettore modello nella UI; executive summary come slide di apertura PPTX / dentro il Report; persistenza in DB. **Nessuna migrazione, nessuna dipendenza.**

## Open questions
Nessuna (design approvato: input=pannelli, formato=headline+bullet, lazy+cache non-persistito, sopra gli indici, entità escluse dal v1).

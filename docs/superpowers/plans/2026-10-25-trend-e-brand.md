# Trend e brand — Piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrare nella sezione «Trend e brand» i brand più citati (barre cliccabili verso i post), con una lista di brand scelta dall'utente in Collegamenti e proposta dall'AI, verificata sui dati reali.

**Architecture:** Un endpoint nuovo (`POST /projects/{id}/brands/suggest`) calcola proposte con un modello AI e le verifica con lo stesso motore di corrispondenza dello store dei brand; il salvataggio riusa `index-config` (`tracked_brands`); l'interfaccia aggiunge una scheda «Brand tracciati» con editor in Collegamenti e una scheda «Brand più citati» nel Trend basata sul componente `Bars` esistente.

**Tech Stack:** FastAPI + SQLAlchemy + pytest (backend, `cd backend && python -m pytest`), React + TypeScript + Vite + vitest (frontend).

**Spec:** `docs/superpowers/specs/2026-10-25-trend-e-brand-design.md`

## Global Constraints

- Nessuna migrazione, nessun nuovo campo nel database. Il PUT di `index-config` e le sue regole restano com'erano.
- `tracked_brands`: massimo **10** brand; ciascuno con 1-20 parole chiave (validazione esistente in `_validate_config`); le proposte dell'AI hanno 1-5 parole chiave di almeno **3 caratteri**, nome ≤ **40** caratteri.
- Campione per l'AI: `sample_for_taxonomy(rows, cap=300)`; verifica su **5.000** testi al massimo.
- Funzione a pagamento: solo **admin/owner** (`require_role("admin")`, come `api/sources.py`), mai chiamata dai test (AI simulata), mai chiamata dal vivo senza il via dell'utente.
- Nessuna chiave in file/comandi/output; testi dell'interfaccia in italiano, identificatori in inglese; progetti RepTech invariati.
- **Niente commit finché l'utente non li chiede.** Comandi: backend `cd backend && python -m pytest <file> -q -o addopts=""`; frontend `cd frontend && npx vitest run <file>`, `npx tsc --noEmit -p .`, `npm run build`; deploy `docker compose -f docker-compose.yml -f docker-compose.local8002.yml up -d --build frontend` (e `... up -d --build backend` per il server).

## Review Focus

1. Membro **non admin** che chiama `suggest` → 403; progetto di altra organizzazione → 404 (Task 1).
2. **Nessuna chiave AI** → 409 con il messaggio esistente, non 502 (Task 1).
3. L'AI risponde con **testo non JSON, doppioni, brand già tracciati, oltre 10 voci, parole chiave corte** → lista pulita, nessuna eccezione (Task 1).
4. Brand proposti ma **assenti dai dati** (0 corrispondenze) scartati; conteggi uguali a quelli di `assign_themes` (Task 1).
5. **Salvataggio** dall'editor: le altre impostazioni (pesi, soglie, `bw_sync`) restano; più di 10 brand → messaggio, non invio (Task 2-3).
6. **Progetto senza testi** → 200 e lista vuota; **stesse chiamate ripetute** → la seconda non richiama l'AI (Task 1).
7. **Trend senza brand configurati** → stato vuoto con pulsante verso Collegamenti, non barre vuote (Task 4).

---

## File Structure

- Create `backend/app/ai/brand_suggest.py` (+ `backend/tests/test_brand_suggest.py`): Protocol, generatore LiteLLM/Fake, `get_brand_suggester`, `parse_suggestions`, `clean_suggestions`.
- Modify `backend/app/metrics/brand_store.py`: `match_counts`.
- Create `backend/app/api/brands.py` (+ test API); modify `backend/app/main.py` (registrazione router).
- Create `frontend/src/lib/brands.ts` (+ `brands.test.ts`); modify `frontend/src/api.ts`, `frontend/src/lib/connections.ts` (+ test).
- Create `frontend/src/components/connections/BrandsManager.tsx`; modify `ConnectionsPage.tsx`.
- Modify `frontend/src/components/lens/sections/TrendSection.tsx`, `ctx.ts`, `frontend/src/lib/nav.ts` (+ test), `frontend/src/App.tsx`, `ReportSection.tsx`, `scripts/layout_audit.py`, `scripts/click_audit.py`, `CLAUDE.md`, `AGENTS.md`.

---

### Task 1: Server — «Suggerisci brand»

**Files:**
- Create: `backend/app/ai/brand_suggest.py`, `backend/app/api/brands.py`, `backend/tests/test_brand_suggest.py`, `backend/tests/test_brands_api.py`
- Modify: `backend/app/metrics/brand_store.py`, `backend/app/main.py`

**Interfaces:**
- Consumes: `complete(messages, *, model, db, org_id)` (`app/ingest/ai/llm.py`); `sample_for_taxonomy(rows, cap)` (`app/ai/themes.py`); `assign_themes(rows, taxonomy)` e `_pseudo_taxonomy` (`app/metrics/themes.py`, `app/metrics/brand_store.py`); `_require_project`, `_get_or_seed_config`, `_panel_cache_key`, `_fetch_rows` (`app/api/analytics.py`); `require_role("admin")`, `AuthCtx` (`app/api/deps.py`); `NoProviderConfiguredError`; pattern da imitare: `app/ai/peak_summary.py` (Protocol / LiteLLM / Fake / DI) e la rotta `peak_summary` di `analytics.py` (ri-sollevare `NoProviderConfiguredError`, altrimenti 502).
- Produces:
  - `class BrandSuggester(Protocol): def suggest(self, *, texts: list[str], model: str | None = None, db=None, org_id=None) -> str` (restituisce il testo grezzo del modello);
  - `LiteLLMBrandSuggester`, `FakeBrandSuggester(raw: str)`, `get_brand_suggester() -> BrandSuggester`;
  - `parse_suggestions(raw: str) -> list[dict]` (estrae l'array JSON `[{"name","keywords"}]`, qualsiasi errore → `[]`);
  - `clean_suggestions(raw: list[dict], existing_names: list[str], limit: int = 10) -> list[dict]`;
  - `match_counts(texts: list[str], brands: list[dict]) -> dict[str, int]` in `brand_store.py` (chiave = nome del brand);
  - rotta `POST /projects/{project_id}/brands/suggest` con body `{"model": str | None}` → `{"suggestions": [{"name","keywords","sample_mentions"}], "checked": int}`.

- [ ] **Step 1: Test che falliscono** in `test_brand_suggest.py`: `parse_suggestions('testo [{"name":"Eni","keywords":["eni"]}] fine')` → un elemento; `parse_suggestions("niente json")` → `[]`; `parse_suggestions('[{"name":')` → `[]`; `clean_suggestions` scarta nomi vuoti o > 40 caratteri, parole chiave < 3 caratteri, doppioni di nome (senza maiuscole), i nomi già in `existing_names`, tronca a 5 parole chiave e a `limit` voci, scarta i brand rimasti senza parole chiave; `match_counts(["Eni e Enel", "solo Eni", "altro"], [{"name":"Eni","keywords":["eni"]},{"name":"Enel","keywords":["enel"]}])` → `{"Eni": 2, "Enel": 1}` e `match_counts([], …)` → tutti 0.
- [ ] **Step 2:** `python -m pytest tests/test_brand_suggest.py -q -o addopts=""` → FAIL (moduli mancanti).
- [ ] **Step 3: Implementa** `brand_suggest.py` (prompt in italiano come da spec §2: solo array JSON, fino a 12 brand, 1-5 varianti di scrittura, niente luoghi/persone/parole comuni; testi nel prompt elencati con «- » e troncati) e `match_counts` in `brand_store.py` riusando `assign_themes` con la tassonomia finta dei brand.
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Test API (falliscono)** in `test_brands_api.py` con `FakeBrandSuggester` via `app.dependency_overrides[get_brand_suggester]` (come `test_peak_summary_api.py`) e il fixture `client`/`raw_client` esistenti: (a) admin con progetto e mention che contengono «Eni» → 200, una proposta con `sample_mentions ≥ 1`, `checked` = n. testi controllati; (b) proposta con 0 corrispondenze scartata; (c) brand già tracciato scartato; (d) risposta non JSON → `suggestions: []` e 200; (e) progetto senza testi → 200 e lista vuota, generatore **non** chiamato; (f) seconda chiamata identica → il generatore (contatore) è stato chiamato una volta sola; (g) membro non admin (`raw_client` con sessione di ruolo `member`, vedi test dei ruoli esistenti) → 403; (h) progetto di un'altra organizzazione → 404; (i) generatore che solleva `RuntimeError` → 502; (j) nessuna chiave AI (monkeypatch come in `test_default_model.py::test_peak_summary_no_provider_returns_409`) → 409.
- [ ] **Step 6:** FAIL. **Step 7: Implementa** `api/brands.py` (router `prefix="/projects/{project_id}/brands"`) e registralo in `main.py` accanto a `lens_routes.router`; testi del campione con `_fetch_rows(db, project_id, None, None, None, True, True, columns=("id","text","sentiment","reach"))`; verifica sui testi più recenti fino a 5.000; cache con `_panel_cache_key(db, "brand-suggest", project_id, config, model or "")` su `graph_cache.panels` (stesso uso delle altre rotte cacheate); `audit` non richiesto.
- [ ] **Step 8:** `python -m pytest tests/test_brand_suggest.py tests/test_brands_api.py -q -o addopts=""` → PASS; poi l'intera suite backend `python -m pytest -q -o addopts=""` → verde (annota il numero).

### Task 2: Funzioni pure del frontend, chiamata API, scheda «Brand tracciati» nel modello

**Files:**
- Create: `frontend/src/lib/brands.ts`, `frontend/src/lib/brands.test.ts`
- Modify: `frontend/src/api.ts`, `frontend/src/lib/connections.ts`, `frontend/src/lib/connections.test.ts`

**Interfaces:**
- Produces:
  - `export type TrackedBrand = { name: string; keywords: string[] }`;
  - `parseKeywords(csv: string): string[]` (separa su virgola, taglia, toglie vuoti e doppioni senza maiuscole);
  - `mergeBrands(current: TrackedBrand[], picked: TrackedBrand[], limit = 10): { brands: TrackedBrand[]; dropped: number }` (nomi senza maiuscole unici; quelli oltre il limite contati in `dropped`);
  - `cleanBrands(list: TrackedBrand[]): TrackedBrand[]` (taglia gli spazi, scarta nome vuoto o senza parole chiave);
  - `validateBrands(list: TrackedBrand[]): string | null` («Massimo 10 brand», «Ogni brand ha bisogno di un nome e di almeno una parola chiave», «Massimo 20 parole chiave per brand», nomi doppi);
  - in `api.ts`: `export interface BrandSuggestion { name: string; keywords: string[]; sample_mentions: number }` e `export async function suggestBrands(projectId: number, model?: string): Promise<{ suggestions: BrandSuggestion[]; checked: number }>` che lancia `Error` con il `detail` del server (come `srcJson`);
  - `ConnectionManage` guadagna `"brands"`; `ConnectionInputs` guadagna il campo **facoltativo** `trackedBrands?: { name: string }[] | null` (assente = `null` = stato ignoto, così `ConnectionsPage` compila anche prima del Task 3); `buildConnections(i, isAdmin)` aggiunge la scheda `brands` («Brand tracciati») **in fondo al gruppo listening**: connessa con «N brand: nome1, nome2…» se ce n'è almeno uno, `todo` con «Nessun brand: aggiungili o fatti proporre dall'AI» se la lista è vuota, `unknown` se `trackedBrands` è `null` o assente; per non admin `restricted` («Le gestiscono gli amministratori dell'organizzazione») senza `manage`; per admin `manage: "brands"`.

- [ ] **Step 1: Test** in `brands.test.ts` (parseKeywords: «Eni, eni , Enel,,» → `["Eni","Enel"]`; mergeBrands: nomi uguali senza maiuscole non raddoppiano, 9 + 3 proposte → 10 e `dropped` = 2; cleanBrands scarta righe vuote; validateBrands: 11 brand → messaggio, nome doppio → messaggio, lista valida → `null`) e in `connections.test.ts` (scheda `brands` per admin con 0/2 brand/`null`; non admin → `restricted` indipendente da `trackedBrands`; l'ordine dei gruppi e delle altre schede non cambia).
- [ ] **Step 2:** FAIL. **Step 3: Implementa** (`TrackedBrand` va riusato anche dal tipo `IndexConfigData.tracked_brands` se possibile senza cambiare i tipi pubblici esistenti). **Step 4:** PASS; poi `npx tsc --noEmit -p . && npx vitest run && npm run build` verdi.

### Task 3: Editor «Brand tracciati» in Collegamenti

**Files:**
- Create: `frontend/src/components/connections/BrandsManager.tsx`
- Modify: `frontend/src/components/connections/ConnectionsPage.tsx`

**Interfaces:**
- Consumes: Task 2 (`parseKeywords`, `mergeBrands`, `cleanBrands`, `validateBrands`, `suggestBrands`, `BrandSuggestion`, `ConnectionManage` con `"brands"`); `getIndexConfig(projectId)` e `updateIndexConfig(projectId, config)` (`api.ts`).
- Produces: `BrandsManager({ projectId, onChanged }: { projectId: number; onChanged?: () => void })`; in `ConnectionsPage` il pannello `brands` si monta come gli altri e `ConnectionInputs.trackedBrands` si legge da `getIndexConfig` (già caricato per il resto: `cfg.value.tracked_brands ?? []`, `null` se la chiamata fallisce).

- [ ] **Step 1: `BrandsManager`:** all'apertura `getIndexConfig`; stato locale della lista; riga per brand (nome, parole chiave in un campo di testo separate da virgola con `parseKeywords`, pulsante «Rimuovi»); «Aggiungi brand» (disabilitato a 10); sezione AI: pulsante «Suggerisci con AI» → riquadro di conferma («Verrà fatta una chiamata a un modello AI a pagamento su circa 300 post. Continuare?», pulsanti «Continua» e «Annulla») → `suggestBrands`; proposte come caselle (nome, parole chiave, «trovato in N testi su M controllati» usando `checked`), «Aggiungi selezionati» usa `mergeBrands` e, se `dropped > 0`, avvisa «Oltre il limite di 10 brand: N proposte non aggiunte»; «Salva» fa `validateBrands` e poi `updateIndexConfig(projectId, { ...configLetta, tracked_brands: cleanBrands(lista) })`, mostra «Salvato. I conteggi si aggiornano in pochi minuti.» e chiama `onChanged`; errori (409/502/422) mostrati con il testo del server; stato di caricamento sui pulsanti; mai una chiamata AI al montaggio.
- [ ] **Step 2: `ConnectionsPage`:** `PANEL` per `brands` → `BrandsManager` con `onChanged` che rilegge gli stati; `trackedBrands` negli input; etichetta del pulsante Gestisci invariata.
- [ ] **Step 3:** test statico `BrandsManager.test.tsx` solo per ciò che non richiede rete (es. esportare e testare una piccola funzione pura di presentazione se utile); altrimenti spiegare nel report perché la copertura è nelle funzioni pure e nella verifica dal vivo del Task 5.
- [ ] **Step 4:** `npx tsc --noEmit -p . && npx vitest run && npm run build` verdi.

### Task 4: «Trend e brand» — nome e scheda «Brand più citati»

**Files:**
- Modify: `frontend/src/lib/nav.ts`, `frontend/src/lib/nav.test.ts`, `frontend/src/App.tsx`, `frontend/src/components/lens/ctx.ts`, `frontend/src/components/lens/sections/TrendSection.tsx`, `frontend/src/components/lens/sections/ReportSection.tsx`, `scripts/layout_audit.py`, `scripts/click_audit.py`

**Interfaces:**
- Consumes: `Bars({ rows, by, color?, title, drill, top?, skip? })`; `SectionCtx.go`; `goConnections(focus: ConnectionManage | null)` in `App.tsx`.
- Produces: `SectionCtx["go"]` accetta anche `"brands"` (= Collegamenti con la scheda Brand tracciati aperta); `App.tsx` lo mappa su `goConnections("brands")` nel `onGo` di `LensWorkspace`.

- [ ] **Step 1: Test nav** (fallisce): l'etichetta della voce `trend` è «Trend e brand». **Step 2:** FAIL. **Step 3:** cambia l'etichetta in `lib/nav.ts`, `TITLES.trend` = «Trend e brand» e `SUBTITLES.trend` = «Evoluzione nel tempo di volumi, temi e brand: chi si cita di più e come cambia» in `App.tsx`, la voce «Trend e brand» in `ReportSection.tsx`, e in entrambi gli script di controllo il nome della sezione (`Trend` → `Trend e brand`; attenzione: `get_by_text(..., exact=True)`). **Step 4:** PASS.
- [ ] **Step 5: `TrendSection`:** sopra «Andamento per mese» una `LensCard` «Brand più citati» (nota «Clicca una barra per i post»): se `payload.brands.length > 0` → `<Bars rows={rows} by="pr" title="Brand" drill={drill} top={10} />`; altrimenti testo «Nessun brand configurato.» più `Button` «Configura i brand» che chiama `go("brands")`. Aggiorna `ctx.ts` e il `onGo` di `LensWorkspace` in `App.tsx`.
- [ ] **Step 6:** `npx tsc --noEmit -p . && npx vitest run && npm run build` verdi.

### Task 5: Verifica dal vivo e documentazione

**Files:**
- Modify: `CLAUDE.md`, `AGENTS.md`, `docs/superpowers/specs/2026-10-25-trend-e-brand-design.md` (riga finale «Stato: realizzato (data)»)

- [ ] **Step 1: Deploy** backend e frontend (comandi nei vincoli) e attesa di `http://localhost:8002/ready` = 200.
- [ ] **Step 2: Controlli:** `scripts/click_audit.py` (nessun `NO` oltre «Post che generano più conversazione») e `scripts/layout_audit.py --widths 1440,1024,800` su Trend e brand, Collegamenti, Sintesi, Temi, Dati (0 sovrapposizioni), con credenziali di sviluppo prese dalle variabili del container senza stamparle (`dc exec -T backend printenv …` in variabili di shell).
- [ ] **Step 3: Prova dal vivo senza AI** (progetto Brandwatch), con uno script nel scratchpad: apri Collegamenti → Brand tracciati → Gestisci; verifica l'elenco, la conferma di costo che compare premendo «Suggerisci con AI» (**premi «Annulla»**, non «Continua»); aggiungi un brand di prova con parole chiave presenti nei dati (es. una parola frequente dai testi), salva, aspetta che lo store si ricostruisca (poll su `GET /projects/{id}/lens/rows` finché `brands` contiene il nome, massimo 5 minuti), apri Trend e brand, confronta il numero della barra con il numero di post nel pannello aperto cliccandola; **poi ripristina** `tracked_brands` com'era (rileggi e riscrivi la lista originale) e verifica che la configurazione sia tornata identica (tutti i campi tranne i brand non devono cambiare durante la prova).
- [ ] **Step 4:** Documentazione: un punto «**Trend e brand (2026-10-25):**» in `CLAUDE.md` e `AGENTS.md` dopo il punto «Collegamenti / Dati / Impostazioni» (endpoint `brands/suggest`, verifica sui dati, scheda in Collegamenti, sezione Trend e brand, cache, permessi admin, nessuna chiamata AI senza conferma); riga di stato nella spec.
- [ ] **Step 5: Checkpoint finale:** tutto verde (backend, vitest, tsc, build), riepilogo con prove e cose non provate (in particolare la chiamata AI reale); **proporre** il commit, non farlo.

# AI opzionale — Fasi F1 (interruttore) e F2 (stima, consumi, tetto) — Piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ogni organizzazione parte con l'AI spenta; l'AI si accende da Collegamenti → «Chiavi dei modelli AI» e usa solo le chiavi dell'org; nessuna chiamata parte da sola; ogni bottone AI mostra una stima prima di partire e ogni chiamata finisce in un registro dei consumi con un tetto mensile morbido.

**Architecture:** Un solo controllo di policy (`app/ai/policy.py:ensure_ai_allowed`) chiamato dall'imbuto `complete()` (garanzia), da `resolve_default_model` (pre-flight dei job) e da una dipendenza FastAPI sugli endpoint AI (409 prima di letture pesanti). Errori AI con una base comune `AiUnavailableError` (campo `code`) e un solo handler 409. In F2 `complete()` scrive `ai_usage` con i token reali di `response.usage`, in una sessione propria; la stima usa gli stessi «pianificatori» (campionamento + costruzione dei messaggi) dell'azione vera.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic + Postgres/SQLite (pytest), LiteLLM (solo in `app/ingest/ai/llm.py`), React + TS (vitest, `renderToStaticMarkup`, niente jsdom), `tzdata` (già in requirements) per il mese di Roma.

**Spec:** `docs/superpowers/specs/2026-10-25-ai-opzionale-design.md` (§2 inventario, §4.1–4.5, §5 righe F1/F2, §6 test, §7 decisioni). Le decisioni 1, 2 e 7 sono vincolanti come scritte qui sotto.

## Global Constraints

- **Default AI spenta per tutte le org, Internal compresa.** Assenza della riga `org_ai_settings` = spenta. La migrazione F1 inserisce una riga `ai_enabled=false` per **ogni** org esistente.
- **Solo chiavi dell'org.** Con `db`+`org_id` la chiave viene SOLO da `ProviderKey`; mai da `.env`. L'env resta solo per le chiamate **offline** esplicite (`complete(..., offline=True)`: pacchetto `ml/reptech_ml`, CLI di sviluppo). Una chiamata web senza contesto org è vietata (`AiDisabledError`). Il flag `allow_instance_keys` NON esiste.
- Accendere l'AI richiede ≥1 `ProviderKey` dell'org (422 «Per accendere l'AI salva prima almeno una chiave.»). Cancellare l'ultima chiave spegne l'AI (evento di registro).
- Messaggi 409 (corpo `{detail, code, request_id}`): `ai_disabled` «L'AI è spenta per la tua organizzazione. Un amministratore può accenderla in Collegamenti → Chiavi dei modelli AI.»; `no_provider` testo attuale invariato; `cap_reached` «Tetto mensile AI raggiunto ({spent} € su {cap} €). Il proprietario può alzarlo in Collegamenti → Chiavi dei modelli AI.».
- Interruttore: `require_role("admin")` (owner sempre ammesso). Tetto e prezzi: `require_role("owner")`. Eventi di registro `ai.settings`, `ai.prices` (etichette in `backend/app/security/audit.py`), `audit.record` DOPO il commit.
- **Prezzi non nel codice**: tabella `ai_model_price` per org, in **EUR per milione di token**, compilata dal proprietario. Modello senza prezzo → «stima in soli token · costo non stimabile».
- **Tetto morbido**: `monthly_cap_eur` NULL di default (nessun tetto); `cap_mode` `"warn"` di default (avvisa, non blocca); `"block"` solo se scelto dal proprietario. Mese = mese di calendario Europe/Rome.
- `ai_usage` non ha FK verso `users` (solo `user_id` intero, come `audit_event`); alla cancellazione del progetto le righe restano con `project_id = NULL` (decisione 7).
- `litellm` si importa SOLO in `backend/app/ingest/ai/llm.py` (e nel pacchetto offline `ml/`).
- Testi UI in italiano, identificatori in inglese. **Niente commit** salvo richiesta. **Mai migrazioni sul DB live** e **mai chiamate LLM reali** (test con Fake/monkeypatch). `git status` prima di ogni ondata (working tree condiviso).
- Comandi: backend `cd backend && .venv/bin/python -m pytest <file> -q -o addopts=""`; Postgres usa-e-getta `docker run -d --rm --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16` + `TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest`; frontend `cd frontend && npx vitest run && npx tsc --noEmit -p . && npm run build`.

## Review Focus

1. **Spegnimento a metà job** (sentiment, età, RepTech «Esegui modello»): il batch successivo riceve `AiUnavailableError` → il job si ferma pulito (`status="stopped"`, `stop_reason=code`), NON marca tutti i batch come «falliti» né finisce in 502.
2. **Chiave cancellata con AI accesa:** l'ultima chiave cancellata spegne l'AI; `/ai/status` dice `enabled=false, has_provider=false`; nessun 502.
3. **Org con chiave solo in `.env`** (caso Internal di oggi): `has_provider=false`, accensione rifiutata con 422, `/ai/models` vuoto.
4. **Modello senza prezzo** (anche «Altro…» libero in InsightPanel): stima e consumi mostrano i token e «costo non stimabile», mai `0 €`; il tetto in euro ignora quelle righe ma `/ai/status` dichiara `unpriced_calls_month`.
5. **Risposta LiteLLM senza `usage`** (alcuni provider/OpenRouter): riga `ai_usage` con token stimati (`chars/4`) e `tokens_estimated=true`; nessuna eccezione.

---

## File Structure

- **Create (backend):** `app/ai/errors.py`, `app/ai/policy.py`, `app/ai/usage.py`, `app/ai/estimate.py`, `app/api/ai.py`, `app/models/ai_settings.py` (`OrgAiSettings`, `AiUsage`, `AiModelPrice`), `alembic/versions/hh8c9d0e1f2a_org_ai_settings.py`, `alembic/versions/ii9d0e1f2a3b_ai_usage_and_prices.py`; test `tests/test_ai_policy.py`, `tests/test_ai_status_api.py`, `tests/test_ai_off_invariant.py`, `tests/test_ai_mapping_button.py`, `tests/test_reptech_no_auto_llm.py`, `tests/test_ai_usage.py`, `tests/test_ai_cap.py`, `tests/test_ai_estimate.py`, `tests/test_ai_usage_api.py`.
- **Modify (backend):** `app/ingest/ai/llm.py`, `app/security/keys.py`, `app/ai/models.py`, `app/main.py`, `app/models/__init__.py`, `app/api/{settings,output,themes,ask,brands,analytics,sentiment,age_llm,ingest,reptech_monitor,projects}.py`, `app/ingest/mapping.py` (nessun cambio di logica), `app/reptech/{pipeline,classifier}.py`, `app/ai/{themes,insight,ask,peak_summary,brand_suggest,sentiment,age_estimator}.py` (pianificatori pubblici), `app/ingest/ai/mapping_suggest.py`, `app/security/audit.py`, `ml/reptech_ml/labeling/distill.py` (`offline=True`), `tests/conftest.py`, test esistenti con chiavi da env (elenco nel Task 1).
- **Create (frontend):** `src/lib/aiStatus.ts` (+test), `src/lib/aiEstimate.ts` (+test), `src/components/ai/AiAction.tsx` (+test), `src/components/connections/AiUsagePanel.tsx`, `src/components/connections/AiPricesEditor.tsx`.
- **Modify (frontend):** `src/api.ts`, `src/components/connections/AiKeysManager.tsx`, `src/components/settings/ProviderKeyRow.tsx`, `src/lib/connections.ts` (+test), `src/components/ingest/FileMappingCard.tsx`, `src/components/MappingReview.tsx`, i bottoni AI: `themes/ThemesPanel.tsx`, `report/InsightPanel.tsx`, `dashboard/ExecutiveSummary.tsx`, `ask/AskPanel.tsx`, `dashboard/PeakSays.tsx`, `SentimentEnrichCard.tsx`, `AgeRefineCard.tsx`, `connections/BrandsManager.tsx`, `reptech/EnrichCard.tsx`, `reptech/monitor/{Models,Playground}.tsx`; docs `CLAUDE.md`, `AGENTS.md`.

---

## Ondata F1 — interruttore (rilasciabile da sola)

### Task 1: Tabella `org_ai_settings`, errori comuni, guardia unica, chiavi solo dell'org

**Files:** create `app/ai/errors.py`, `app/ai/policy.py`, `app/models/ai_settings.py` (solo `OrgAiSettings` in questo task), migrazione `hh8c9d0e1f2a`, `tests/test_ai_policy.py`; modify `app/ingest/ai/llm.py`, `app/security/keys.py`, `app/ai/models.py`, `app/main.py`, `app/models/__init__.py`, `ml/reptech_ml/labeling/distill.py`, `tests/conftest.py`; aggiorna i test che oggi contano sul ripiego env: `test_keys.py`, `test_keys_per_org.py`, `test_default_model.py`, `test_ai_models_api.py`, `test_llm_complete.py`, `test_sentiment_enrich.py`, `test_age_llm_api.py`, `test_metrics_daily_triggers.py`, `test_settings_api.py` (verifica con `grep -rln "_API_KEY\|configured_providers\|resolve_api_key" backend/tests`).

**Interfaces — Produces:**
- `app/ai/errors.py`: `class AiUnavailableError(Exception): code: str`; `NoProviderConfiguredError(AiUnavailableError)` `code="no_provider"`; `AiDisabledError(AiUnavailableError)` `code="ai_disabled"`; `AiCapReachedError(AiUnavailableError)` `code="cap_reached"` con attributi `spent_eur: float, cap_eur: float` (usato in F2). `app/ai/models.py` ri-esporta `NoProviderConfiguredError` (import esistenti invariati).
- `OrgAiSettings` (tabella `org_ai_settings`): `org_id` PK+FK `organizations.id`, `ai_enabled bool NOT NULL default false`, `monthly_cap_eur Numeric(10,2) NULL`, `cap_mode Text NOT NULL default 'warn'`, `updated_at`, `updated_by int NULL` (niente FK users).
- `app/ai/policy.py`: `ai_enabled(db, org_id: int) -> bool` (riga assente → False); `ensure_ai_allowed(db, org_id: int | None, *, bypass_switch: bool = False) -> None` (org None → `AiDisabledError`; spenta e non bypass → `AiDisabledError`; in F2 aggiunge il controllo del tetto).
- `complete(messages, *, model=None, db=None, org_id=None, response_format=None, timeout=30.0, offline: bool = False, bypass_switch: bool = False) -> str`: se `offline` → comportamento attuale con chiave da env (nessun registro); altrimenti `ensure_ai_allowed(db, org_id, bypass_switch=...)` **prima** di `import litellm`.
- `resolve_api_key(provider, db=None, org_id=None)`: con `db`+`org_id` → solo `ProviderKey` (None se assente); senza → env (solo uso offline). `configured_providers(db, org_id) -> set[str]`: solo `ProviderKey`.
- `resolve_default_model(db, org_id)`: chiama `ensure_ai_allowed(db, org_id)` prima di tutto.

- [ ] **Step 1: test (falliscono)** in `tests/test_ai_policy.py`: `test_no_row_means_disabled`; `test_complete_raises_ai_disabled_before_litellm` (monkeypatch `litellm.completion` che solleva `AssertionError`; con AI spenta `complete(..., db, org_id)` solleva `AiDisabledError`); `test_complete_without_org_is_disabled_unless_offline` (`complete(msgs)` → `AiDisabledError`; `complete(msgs, offline=True)` con env `ANTHROPIC_API_KEY` e litellm finto → chiamato con quella chiave); `test_env_key_ignored_for_org` (env impostata, nessuna `ProviderKey`, AI accesa → `resolve_api_key("anthropic", db, org) is None`, `configured_providers == set()`, `resolve_default_model` → `NoProviderConfiguredError`); `test_bypass_switch_allows_key_test` (spenta + `bypass_switch=True` + `ProviderKey` → litellm finto chiamato); `test_resolve_default_model_checks_switch`; `test_409_codes` (endpoint `GET /projects/{id}/analytics/peak-summary` con AI spenta → 409 `code=="ai_disabled"`; accesa senza chiave → 409 `code=="no_provider"` e `detail` invariato).
- [ ] **Step 2:** FAIL. **Step 3: implementa** errori, modello, policy, `complete`, `keys`, `resolve_default_model`; in `main.py` sostituisci l'handler `NoProviderConfiguredError` con uno su `AiUnavailableError` che sceglie il messaggio per `code` (Global Constraints) e aggiunge `code` al corpo. `distill.py`: `complete(..., offline=True)`.
- [ ] **Step 4: migrazione `hh8c9d0e1f2a`** (`down_revision="gg7b8c9d0e1f"`; verifica prima `alembic heads` = `gg7b8c9d0e1f`): crea la tabella; `INSERT INTO org_ai_settings (org_id, ai_enabled, cap_mode) SELECT id, false, 'warn' FROM organizations` (Internal compresa); downgrade = drop. Mirror in `create_all` via il modello.
- [ ] **Step 5: conftest.** Il fixture `client` inserisce `OrgAiSettings(org_id=db_org_id, ai_enabled=True)` (commento: «simula l'admin che ha acceso l'AI: i test esistenti usano generatori Fake via DI»); nuovi fixture `ai_off(db)` (mette `ai_enabled=False`) e `org_key(db, provider="anthropic")` (inserisce `ProviderKey` con `encrypt("test-key")`). `raw_client` resta col default spento.
- [ ] **Step 6: aggiorna i test con ripiego env** sostituendo `monkeypatch.setenv("<X>_API_KEY")` con `org_key`; `test_resolve_falls_back_to_env` diventa `test_resolve_ignores_env_with_org_context`; `test_configured_providers_union_db_and_env` → `test_configured_providers_db_only`; `test_complete_falls_back_to_settings_without_org` → usa `offline=True`; `test_resolve_no_org_context_uses_env_not_db` resta (percorso offline).
- [ ] **Step 7:** PASS del file nuovo + suite backend completa su SQLite.

### Task 2: `GET /ai/status`, `PUT /ai/settings`, chiavi e modelli coerenti con l'interruttore

**Files:** create `app/api/ai.py`, `tests/test_ai_status_api.py`; modify `app/main.py` (router), `app/api/settings.py`, `app/api/output.py` (`/ai/models`), `app/security/audit.py` (etichette `ai.settings` «Impostazioni AI», `ai.prices` «Prezzi modelli AI»).

**Interfaces — Produces:**
- `GET /ai/status` (ogni membro) → `{"enabled": bool, "has_provider": bool, "providers": list[str], "can_manage": bool}` (F2 aggiunge `cap_eur`, `cap_mode`, `spent_month_eur`, `unpriced_calls_month`, `cap_exceeded`). `can_manage` = ruolo admin/owner.
- `PUT /ai/settings` (admin) body `{"ai_enabled": bool}` → stato come sopra; accensione senza `ProviderKey` → 422 (testo in Global Constraints); evento `ai.settings` `{enabled}`.
- `DELETE /settings/llm-keys/{provider}`: se era l'ultima chiave e l'AI è accesa → `ai_enabled=False` + evento `ai.settings` `{enabled: false, reason: "last_key_deleted"}`.
- `_status(...)` in `settings.py`: niente più `source="env"` (solo `"db"` o `None`). `test_llm_key` usa `complete(..., bypass_switch=True)` (si può provare una chiave con l'AI spenta: è il passo che precede l'accensione).
- `GET /ai/models` con AI spenta → `{"default": null, "models": []}`.

- [ ] **Step 1: test (falliscono):** `test_status_default_off` (`raw_client` con sessione reale: `enabled False`, `has_provider False`); `test_enable_requires_org_key` (422, poi con `org_key` 200 `enabled True`); `test_env_key_does_not_enable` (env impostata, nessuna `ProviderKey` → 422); `test_member_cannot_toggle` (ruolo `member` → 403); `test_delete_last_key_turns_off`; `test_models_empty_when_off`; `test_key_test_works_when_off` (litellm finto, `{"ok": true}`); `test_settings_audit_event` (una riga `audit_event` `ai.settings` dopo il PUT).
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS + `tests/test_settings_api.py` verde.

### Task 3: 409 presto sugli endpoint AI e job che si fermano puliti

**Files:** modify `app/api/{output,themes,ask,brands,analytics,sentiment,age_llm,reptech_monitor}.py`, `app/reptech/classifier.py` (`run_classification`, `classify_into_predictions`), `app/ai/policy.py` (nuova dipendenza); test in `tests/test_ai_policy.py`.

**Interfaces — Produces:** `require_ai_enabled(ctx: AuthCtx = Depends(get_current_user), db = Depends(get_db)) -> AuthCtx` in `app/ai/policy.py` (chiama `ensure_ai_allowed`). Stato job `{"status": "stopped", "stop_reason": "<code>"}` per sentiment, età LLM e job modelli RepTech.

- [ ] **Step 1: test (falliscono):** parametrizzato `test_ai_endpoints_409_when_off` su: `POST /projects/{id}/insight`, `POST /projects/{id}/ask`, `POST /projects/{id}/themes/generate`, `GET .../analytics/peak-summary`, `POST .../sentiment/enrich`, `POST .../age/refine` (path reale da `api/age_llm.py`), `POST .../brands/suggest`, `POST .../reptech/monitor/models/run` con `backend="llm"`, playground/batch con modello LLM; ognuno con `ai_off` → 409 `code=="ai_disabled"` e un generatore Fake che conta le chiamate = 0. `test_job_stops_when_ai_turned_off` (sentiment con `_BATCH=2`, scorer Fake che solleva `AiDisabledError` al 2° batch → `status=="stopped"`, `failed==0` per il batch interrotto, righe del 1° batch salvate).
- [ ] **Step 2:** FAIL. **Step 3: implementa:** `Depends(require_ai_enabled)` su quegli endpoint (prima di `_require_project` pesanti va bene dopo: deve solo precedere letture righe e LLM); ovunque oggi c'è `except NoProviderConfiguredError: raise` → `except AiUnavailableError: raise` prima di `except Exception`; nei loop a batch (`api/sentiment.py`, `api/age_llm.py`, `reptech/classifier.py:215`) `except AiUnavailableError` → interrompi il loop e imposta lo stato «stopped».
- [ ] **Step 4:** PASS + suite completa.

### Task 4: Mapping AI da automatico a bottone

**Files:** modify `app/api/ingest.py` (preview senza suggester + nuovo endpoint), `app/schemas/ingest.py`; create `tests/test_ai_mapping_button.py`; frontend `src/api.ts`, `src/components/ingest/FileMappingCard.tsx`, `src/components/MappingReview.tsx`.

**Interfaces — Produces:**
- La preview chiama `propose_mapping(..., suggester=None)`; `get_mapping_suggester` resta e si usa solo nel nuovo endpoint.
- `POST /projects/{project_id}/ingest/datasets/{dataset_id}/ai-mapping` (dipendenza `require_ai_enabled`) body `{"mapping": {column: field | null}}` → `list[ColumnProposalOut]` con `source="ai"`, `confidence=0.6`, solo per le colonne `null` (max `_AI_MAX_COLUMNS`), campi ∈ `FIELD_TYPES`. Dataset di altro progetto o non in `status="preview"` → 404. Rilegge il file con `ExtractedFile` dai campi del `Dataset` (stesso costrutto del confirm) e `_parse_preview_file`. Errore del provider → 502 «Suggerimento AI non disponibile».
- Frontend: `suggestMappingAi(projectId, datasetId, mapping): Promise<ColumnProposal[]>`; in `FileMappingCard` (solo `status==="review"`) un `<AiAction feature="mapping">` «Suggerisci con AI» che applica le proposte alle colonne vuote (l'utente può ancora cambiarle).

- [ ] **Step 1: test (falliscono):** `test_preview_never_calls_suggester` (suggester spy via `dependency_overrides`, AI accesa, file con campi chiave mancanti → contatore 0, colonne restano `unmapped`); `test_ai_mapping_endpoint_maps_only_unresolved`; `test_ai_mapping_404_other_project`; `test_ai_mapping_409_when_off`.
- [ ] **Step 2:** FAIL. **Step 3: implementa backend.** **Step 4:** PASS (anche `tests/test_ingest*.py` esistenti: aggiorna i test che si aspettavano proposte AI alla preview).
- [ ] **Step 5: frontend** (dopo il Task 6, che fornisce `AiAction`): bottone + test statico che il bottone non compare con `status="ok"`.

### Task 5: RepTech senza classificazione LLM automatica

**Files:** modify `app/reptech/pipeline.py`; create `tests/test_reptech_no_auto_llm.py`; aggiorna i test RepTech che si aspettavano `llm:` dopo il confirm.

**Interfaces — Produces:** `run_pipeline` classifica i contenuti nuovi SEMPRE con `LexiconReptechClassifier` (rimuovi `_pick_classifier` e il pre-flight `resolve_default_model`); se il modello attivo del registro è `backend=="llm"`, `job["warning"]` = «Nuovi contenuti classificati con il lessico (gratuito). Per usare il modello AI attivo avvia «Esegui modello» in Monitoraggio modelli: vedrai prima la stima del costo.». L'LLM resta disponibile solo da `POST .../reptech/monitor/models/run` (bottone esplicito con stima, F2). Registro e attivazione invariati.

- [ ] **Step 1: test (falliscono):** `test_confirm_with_org_key_uses_lexicon` (AI accesa, `org_key`, modello LLM attivo nel registro, `complete` monkeypatchato che solleva → confirm + arricchimento inline: classificatore `lexicon@v1`, nessuna chiamata, warning presente); `test_dictionary_upload_does_not_call_llm`; `test_model_run_still_uses_llm` (Fake classifier via `start_model_job` invariato).
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS + `tests/test_reptech*.py` + `test_reptech_demo_seed.py` verdi. Nota nel report: i numeri delle demo cambiano (lessico invece di LLM).

### Task 6: Frontend — stato AI, `<AiAction>`, interruttore nel pannello chiavi

**Files:** create `src/lib/aiStatus.ts` (+ `aiStatus.test.ts`), `src/components/ai/AiAction.tsx` (+ `AiAction.test.tsx`); modify `src/api.ts`, `AiKeysManager.tsx`, `ProviderKeyRow.tsx`, `src/lib/connections.ts` (+ test), tutti i componenti con bottoni AI (elenco File Structure).

**Interfaces — Produces:**
- `getAiStatus(): Promise<AiStatus>`, `setAiEnabled(enabled: boolean): Promise<AiStatus>` in `api.ts`; tipo `AiStatus = { enabled: boolean; has_provider: boolean; providers: string[]; can_manage: boolean; cap_eur?: number | null; cap_mode?: "warn" | "block"; spent_month_eur?: number; unpriced_calls_month?: number; cap_exceeded?: boolean }`.
- `aiActionState(status: AiStatus | null): "loading" | "hidden" | "hint" | "ready"` (null → loading; spenta e `can_manage` → hint; spenta e non admin → hidden; accesa → ready); `useAiStatus(): { status: AiStatus | null; refresh(): void }` con una richiesta per sessione (cache di modulo, `refresh` dopo il toggle).
- `<AiAction feature label onRun disabled? variant? />`: `hidden` → nulla; `hint` → riga muted «Disponibile con l'AI accesa (Collegamenti → Chiavi dei modelli AI)»; `ready` → il bottone (F1: `onRun` diretto; F2: stima + conferma). Un errore 409 con `code` mostra il `detail` del server.
- `AiKeysManager`: `ui/switch` «AI accesa per l'organizzazione» (disabilitato senza chiavi, con la frase «Salva almeno una chiave per accendere l'AI»); testo introduttivo senza `.env`: «Le chiavi sono cifrate e valgono solo per la tua organizzazione. Le funzioni AI usano solo queste chiavi e partono solo quando premi un bottone.». `ProviderKeyRow`: via «· da .env». `connections.aiKeys`: detail «AI spenta · …» / «AI accesa · Attivi: …».

- [ ] **Step 1: test (falliscono):** `aiActionState` sui 4 casi; `buildConnections` con `aiEnabled` false/true; render statico di `AiAction` in stato `hint` (contiene la frase) e `hidden` (stringa vuota).
- [ ] **Step 2:** FAIL. **Step 3: implementa** e avvolgi in `<AiAction>` i bottoni di: ThemesPanel («Genera/Aggiorna temi»), InsightPanel e ExecutiveSummary («Genera»), AskPanel (invio), PeakSays («Cosa si dice»), SentimentEnrichCard, AgeRefineCard, BrandsManager («Suggerisci con AI»), reptech EnrichCard (solo se espone un'azione LLM), monitor Models («Esegui modello» con backend llm) e Playground (modello LLM). Con AI spenta i box deterministici (Picco, insight automatici) restano visibili.
- [ ] **Step 4:** PASS; `tsc` + `vitest` + `build` verdi; completa lo Step 5 del Task 4.

### Task 7: Invariante «AI spenta = zero chiamate» e chiusura F1

**Files:** create `tests/test_ai_off_invariant.py`; docs `CLAUDE.md`, `AGENTS.md`.

- [ ] **Step 1: test** `test_ai_off_walks_main_flows`: fixture `ai_off` + `org_key` (la chiave c'è ma l'AI è spenta) + un helper che sostituisce `complete` in **ogni** modulo `app.*` di `sys.modules` dove `getattr(mod, "complete", None) is app.ingest.ai.llm.complete`, più `app.ingest.ai.llm.complete` e `litellm.completion`, con una funzione che solleva `AssertionError("LLM chiamato")`. Percorri: preview+confirm listening (CSV con campi chiave mancanti), preview+confirm RepTech con arricchimento inline (riusa i seed di `tests/test_reptech_*`), `overview`, `summary` (lite e full), `indices`, `lens/rows`, `lens/posts`, `GET /themes`, `GET /projects/{id}/mentions`, export CSV/XLSX/PPTX, un report RepTech PDF, `run_source` su un feed RSS locale (fixture esistente in `tests/test_sources*`), `warmer` eseguito in modo sincrono. Pass = nessuna `AssertionError` e tutte le risposte 2xx.
- [ ] **Step 2: test statico** `test_litellm_only_in_llm_module`: scorre `backend/app/**/*.py` e fallisce se `import litellm` o `from litellm` compare fuori da `app/ingest/ai/llm.py`.
- [ ] **Step 3:** suite completa SQLite **e** Postgres usa-e-getta; `alembic upgrade head` su DB vergine (`citest_mig`) → head `hh8c9d0e1f2a` e righe `org_ai_settings` create per le org seed; `alembic downgrade -1` pulito.
- [ ] **Step 4:** aggiorna `CLAUDE.md`/`AGENTS.md` (bullet «AI opzionale F1»: default spenta, solo chiavi org, guardia unica, codici 409). Prova dal vivo SOLO dopo approvazione dell'utente al deploy (il backend al boot applica la migrazione: Internal diventa «spenta»; avvisare prima).

---

## Ondata F2 — stima, consumi, prezzi, tetto

### Task 8: Registro `ai_usage` e prezzi `ai_model_price`

**Files:** modify `app/models/ai_settings.py` (`AiUsage`, `AiModelPrice`), `app/ingest/ai/llm.py`, `app/api/projects.py` (`delete_project_cascade`); create `app/ai/usage.py`, migrazione `ii9d0e1f2a3b` (`down_revision="hh8c9d0e1f2a"`), `tests/test_ai_usage.py`.

**Interfaces — Produces:**
- `AiUsage` (`ai_usage`): `id`, `org_id` FK organizations, `project_id int NULL` FK projects, `user_id int NULL`, `feature Text`, `model Text`, `tokens_in int`, `tokens_out int`, `tokens_estimated bool`, `cost_eur Numeric(12,6) NULL`, `status Text` (`ok`/`error`), `created_at`; indice `ix_ai_usage_org_created (org_id, created_at)`.
- `AiModelPrice` (`ai_model_price`): PK `(org_id, model)`, `input_eur_per_mtok Numeric(10,4)`, `output_eur_per_mtok Numeric(10,4)`, `updated_at`, `updated_by int NULL`.
- `app/ai/usage.py`: `ai_context(feature: str, project_id: int | None = None, user_id: int | None = None)` (context manager su una `ContextVar`; i job a thread lo impostano dentro il worker, perché le ContextVar non passano ai thread); `current_context() -> dict | None`; `price_for(db, org_id, model) -> tuple[float, float] | None`; `cost_eur(tokens_in, tokens_out, price) -> float | None`; `record_usage(bind, *, org_id, model, tokens_in, tokens_out, estimated, status) -> None` (sessione **propria** `Session(bind)`, commit indipendente: non tocca la transazione del chiamante); `month_start_rome(now: datetime) -> datetime` (UTC naive del 1° del mese a Roma).
- `complete()` (non offline): dopo `litellm.completion` legge `response.usage.prompt_tokens/completion_tokens`; se assenti stima `ceil(chars/4)` e `estimated=True`; registra anche gli errori del provider (`status="error"`, token in ingresso stimati, uscita 0) poi rilancia. `feature` dal contesto, altrimenti `"unknown"`; `bypass_switch=True` → `feature="key_test"`.
- `delete_project_cascade`: `UPDATE ai_usage SET project_id = NULL WHERE project_id = :pid` **prima** del delete del progetto.

- [ ] **Step 1: test (falliscono):** `test_usage_row_from_response_usage` (litellm finto con `usage` 120/30 → riga con quei token, `estimated False`); `test_usage_estimated_when_missing` (Review Focus 5); `test_cost_from_org_price` (prezzo 3/15 €/Mtok → `cost_eur == 120*3/1e6 + 30*15/1e6`); `test_cost_null_without_price`; `test_error_call_recorded_then_raised`; `test_usage_does_not_commit_caller_transaction` (oggetto aggiunto e non committato nella sessione del chiamante resta non persistito dopo `complete`; su SQLite StaticPool verificalo con una seconda connessione Postgres nello smoke se SQLite non lo distingue); `test_delete_project_keeps_usage_with_null_project`; `test_month_start_rome` (`2026-11-01 00:30 Europe/Rome` → `2026-10-31 23:30` UTC).
- [ ] **Step 2:** FAIL. **Step 3: implementa** + migrazione. **Step 4: contesto ai call-site:** `with ai_context(...)` in ognuno degli endpoint del Task 3, nel nuovo endpoint mapping (`feature="mapping"`) e dentro i worker dei job (sentiment `sentiment`, età `age_refine`, RepTech `reptech_model_run`/`reptech_monitor`). Valori di `feature`: `mapping, themes, insight, ask, peak_summary, sentiment, age_refine, brand_suggest, reptech_model_run, reptech_monitor, key_test`. Test `test_every_ai_endpoint_sets_feature` (litellm finto, AI accesa, `org_key`: dopo ogni endpoint la riga ha `feature != "unknown"`).
- [ ] **Step 5:** PASS; smoke Postgres del file + `alembic upgrade head` su DB vergine.

### Task 9: Tetto mensile morbido

**Files:** modify `app/ai/policy.py`, `app/api/ai.py`; create `tests/test_ai_cap.py`.

**Interfaces — Produces:** `spent_month_eur(db, org_id) -> float` (somma `cost_eur` NOT NULL con `created_at >= month_start_rome`), `unpriced_calls_month(db, org_id) -> int`; in `ensure_ai_allowed`: se `monthly_cap_eur` non NULL e `spent >= cap` → con `cap_mode=="block"` `AiCapReachedError`, con `"warn"` passa (il `key_test` non è mai bloccato). `PUT /ai/settings` (owner per i campi del tetto; admin solo per `ai_enabled`) accetta `monthly_cap_eur: float | null` (≥0) e `cap_mode: "warn"|"block"` → 422 fuori dominio; evento `ai.settings`. `/ai/status` aggiunge i campi F2 (`cap_exceeded = cap is not None and spent >= cap`).

- [ ] **Step 1: test:** `test_no_cap_by_default`; `test_warn_mode_allows_and_flags` (`cap_exceeded True`, chiamata eseguita); `test_block_mode_raises_409_cap_reached` (corpo con `code=="cap_reached"` e i due importi); `test_job_stops_at_next_batch_on_cap` (riusa lo schema del Task 3: `stop_reason=="cap_reached"`); `test_admin_cannot_set_cap` (403), `test_owner_sets_cap`; `test_unpriced_rows_ignored_in_spent_but_counted`.
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS.

### Task 10: Stima prima dell'azione (`POST /projects/{id}/ai/estimate`)

**Files:** create `app/ai/estimate.py`, `tests/test_ai_estimate.py`; modify `app/api/ai.py`, i moduli AI per esporre pianificatori pubblici: `ai/themes.py`, `ai/insight.py`, `ai/ask.py`, `ai/peak_summary.py`, `ai/brand_suggest.py`, `ai/sentiment.py`, `ai/age_estimator.py`, `ingest/ai/mapping_suggest.py`, `reptech/core/llm_labeler.py` (solo uso), e gli endpoint per usarli.

**Interfaces — Produces:**
- `@dataclass CallPlan: calls: int; input_chars: int; output_tokens_max: int`. Token in ingresso = `ceil(input_chars / 4)`; uscita = `calls * output_tokens_max`.
- Ogni modulo AI espone il pianificatore usato anche dall'azione vera (l'azione costruisce i messaggi con lo stesso codice): `themes.build_taxonomy_messages(sample, exclude_terms) -> list[dict]` (estratto da `_build_prompt`), `insight.build_insight_messages(digest)`, `ask.build_extract_messages(...)`/`build_answer_messages(...)`, `peak_summary._build_messages` → `build_peak_messages`, `brand_suggest.build_messages`, `sentiment.build_messages`, `age_estimator.build_messages`, `mapping_suggest.build_messages(headers, sample_rows, unresolved)`. Lato endpoint, il campionamento (`sample_for_taxonomy`, `select_text_sample`, `peak_context`, query righe target di sentiment/età, i 300 testi di brand) va estratto in funzioni `select_*` riusate da azione e stima.
- `ESTIMATORS: dict[str, Callable[[Session, Project, AuthCtx, dict], CallPlan]]` per le feature del Task 8 (tranne `key_test`). `ask` stima 2 chiamate con il contesto massimo (`build_qa_context` con i cap attuali): è un tetto superiore dichiarato.
- `POST /projects/{project_id}/ai/estimate` (dipendenza `require_ai_enabled`) body `{"feature": str, "model": str | null, "params": dict}` (`params` = gli stessi della chiamata vera: filtri, `week_start`, `polarity`, `top_n`, `question`, `dataset_id`+`mapping`, `backend`/`llm_model`, n. righe batch) → `{"feature", "model", "calls", "tokens_in", "tokens_out_max", "cost_eur": float | null, "priced": bool, "cap_warning": bool, "spent_month_eur": float, "cap_eur": float | null}`. `model` null → `resolve_default_model`. Feature sconosciuta → 422. **Nessuna chiamata LLM.**

- [ ] **Step 1: test (falliscono)** parametrizzato `test_estimate_matches_real_calls[feature]`: AI accesa + `org_key` + `complete` sostituito (helper del Task 7) da un registratore che salva i messaggi e restituisce una risposta minima valida per la feature (fixture `fake_reply[feature]`); per ogni feature: `estimate.calls == chiamate registrate` e `estimate.tokens_in == ceil(somma caratteri dei messaggi registrati / 4)` (per `ask`: `>=`). Più `test_estimate_cost_null_without_price` (Review Focus 4), `test_estimate_cap_warning`, `test_estimate_unknown_feature_422`, `test_estimate_never_calls_llm` (registratore vuoto dopo la stima), `test_estimate_409_when_off`.
- [ ] **Step 2:** FAIL. **Step 3: estrai i pianificatori** senza cambiare i prompt: i test esistenti dei generatori (`tests/test_*insight*`, `*themes*`, `*peak_summary*`, `*brand*`, `*sentiment*`, `*age*`) devono restare verdi **senza modifiche** alle stringhe attese. **Step 4: implementa** `estimate.py` + endpoint. **Step 5:** PASS + suite completa.

### Task 11: API consumi e prezzi

**Files:** modify `app/api/ai.py`; create `tests/test_ai_usage_api.py`.

**Interfaces — Produces:**
- `GET /ai/usage/summary?month=YYYY-MM` (admin; default mese corrente Roma; formato errato → 422) → `{"month", "total_eur", "tokens_in", "tokens_out", "calls", "unpriced_calls", "by_feature": [{feature, calls, tokens_in, tokens_out, cost_eur}], "by_model": [...stesso schema con model], "recent": [ultime 20 righe {created_at, feature, model, project_id, tokens_in, tokens_out, cost_eur, status}], "cap_eur", "cap_mode"}`; solo righe dell'org dell'utente.
- `GET /ai/prices` (admin) → `[{model, input_eur_per_mtok, output_eur_per_mtok, updated_at}]` + i modelli curati senza prezzo con valori `null`; `PUT /ai/prices/{model:path}` (owner) body `{input_eur_per_mtok, output_eur_per_mtok}` (≥0, ≤1000) → riga; `DELETE /ai/prices/{model:path}` (owner) → 204; evento `ai.prices`. Il prezzo vale per le chiamate successive (le righe passate tengono il costo calcolato allora).

- [ ] **Step 1: test:** `test_summary_groups_by_feature_and_model`; `test_summary_isolated_per_org` (`raw_client` due org); `test_summary_month_boundary_rome`; `test_prices_crud_owner_only` (admin PUT → 403); `test_model_with_slashes_in_path` (`openrouter/deepseek/deepseek-chat`); `test_price_change_not_retroactive`.
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS.

### Task 12: Frontend — conferma con stima, «Consumi», prezzi

**Files:** create `src/lib/aiEstimate.ts` (+ test), `src/components/connections/AiUsagePanel.tsx`, `src/components/connections/AiPricesEditor.tsx`; modify `src/components/ai/AiAction.tsx` (+ test), `src/api.ts`, `AiKeysManager.tsx`; rimuovi le conferme inline ormai doppie in `ThemesPanel.tsx` e `BrandsManager.tsx` (il testo «I temi attuali verranno sostituiti» passa come prop `note` di `AiAction`).

**Interfaces — Produces:**
- `estimateAi(projectId, feature, params, model?): Promise<AiEstimate>`, `getAiUsageSummary(month?)`, `listAiPrices()`, `setAiPrice(model, inEur, outEur)`, `deleteAiPrice(model)`, `setAiCap(capEur: number | null, mode)`.
- `formatEstimate(e: AiEstimate): string` → `"≈ 3 chiamate · ≈ 12.400 token · ≈ 0,04 € (stima)"`; senza prezzo → `"≈ 3 chiamate · ≈ 12.400 token · costo non stimabile (manca il prezzo del modello)"`; `calls===1` → «1 chiamata». Numeri con `formatInt` (`useGrouping:"always"`), euro con 2 decimali (4 se < 0,01).
- `AiAction` stato `ready`: clic → `estimateAi(...)` → dialog (`ui/dialog`, `role="alertdialog"`, focus su «Annulla») con `formatEstimate`, la `note` opzionale, avviso «Supererai il tetto mensile (X € su Y €)» se `cap_warning`, bottoni «Annulla» (nessuna richiesta) / «Procedi» (→ `onRun`); errore della stima → messaggio e nessuna esecuzione. Prop nuove: `projectId: number`, `params: Record<string, unknown>`, `model?: string`, `note?: string`.
- `AiUsagePanel` (sezione «Consumi» sotto l'interruttore, admin): totale del mese, tabella per funzione e per modello (etichette italiane: «Temi», «Sintesi», «Chiedi ai dati», «Cosa si dice», «Sentiment», «Età (AI)», «Suggerimento brand», «Mappatura colonne», «RepTech: esegui modello», «RepTech: monitoraggio», «Prova chiave»), ultime chiamate, riga «N chiamate senza prezzo». Owner: campo tetto (vuoto = nessun tetto) + scelta «Avvisa / Blocca». `AiPricesEditor` (owner): una riga per modello con due campi €/Mtok.

- [ ] **Step 1: test (falliscono):** `formatEstimate` sui casi sopra; render statico di `AiAction` col dialog aperto (prop di test `initialEstimate`) che contiene la stima e «Procedi»; mappa etichette feature completa (ogni chiave del Task 8 ha un'etichetta).
- [ ] **Step 2:** FAIL. **Step 3: implementa** e passa `params` reali da ogni bottone (stessi argomenti della chiamata vera). **Step 4:** `tsc` + `vitest` + `build` verdi.

### Task 13: Chiusura F2

- [ ] **Step 1:** suite backend completa su SQLite e su Postgres usa-e-getta; `alembic upgrade head` su DB vergine → `ii9d0e1f2a3b`; `downgrade -2` pulito.
- [ ] **Step 2:** ri-esegui `tests/test_ai_off_invariant.py` (con F2 l'invariante deve valere ancora: nessuna riga `ai_usage` scritta con AI spenta — aggiungi questa asserzione).
- [ ] **Step 3:** `CLAUDE.md`/`AGENTS.md`: bullet «AI opzionale F2» (tabelle, endpoint, ContextVar `ai_context`, prezzi per org, tetto morbido). Deploy e prova dal vivo solo su richiesta dell'utente, senza chiamate LLM reali salvo suo consenso esplicito.

---

## Note per chi esegue

- **Ambiguità risolte qui:** (a) «un solo controllo» = una funzione `ensure_ai_allowed` chiamata da `complete()` (garanzia), da `resolve_default_model` e da una dipendenza (409 presto); (b) `feature`/`project_id` arrivano a `complete()` via `ContextVar` invece di un kwarg obbligatorio su 8 Protocol e relativi Fake; (c) la prova della chiave funziona anche con AI spenta (`bypass_switch`) e non conta nel tetto; (d) le chiamate senza org sono vietate salvo `offline=True` (pacchetto `ml/`); (e) prezzi **per org** (ogni org paga le sue chiavi); (f) RepTech: niente opzione `auto_llm` in F1/F2 — LLM solo da «Esegui modello» con stima.
- **Decisioni ancora aperte del proprietario:** chi compila i prezzi e se servono altre valute (default EUR, per org, vuoti); valore del tetto (default nessuno, «Avvisa»); spec §7.5 RepTech `auto_llm` per la gara; §7.8 se `ai_usage` diventerà dato di fatturazione (M5.3).

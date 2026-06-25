# Gestione chiavi LLM in-app (+ provider economici)

**Data:** 2026-06-25
**Branch previsto:** `gestione-chiavi-llm` (off `main` @ `0f98771`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Oggi le chiavi LLM esistono solo come variabili d'ambiente in `.env` (`ANTHROPIC_API_KEY`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY`), lette via `os.environ`: per attivare l'AI bisogna editare `.env` sul server e riavviare (è la causa del container "keyless" → 502). Questa onda porta la **gestione delle chiavi dentro l'app**: configurarle dalla UI, **cifrate a riposo** nel DB, con un test di validità. In più amplia i **modelli a basso costo** (richiesta utente: "provider che costano meno a pari resa").

**In scope:**
- Cifratura simmetrica (Fernet) con master key dell'app + nuova dep `cryptography`.
- Tabella `provider_keys` (cifrata) + router `app/api/settings.py` (list/set/delete/test).
- Precedenza chiave in-app (DB) > `.env`; `complete()` passa la chiave esplicita a litellm; `available_models` considera DB ∪ env.
- **4° provider gestito: Gemini** (`GEMINI_API_KEY`) + modelli curati economici (Gemini Flash, DeepSeek V3, Llama 3.3 70B), per lo più via la singola chiave OpenRouter.
- Frontend: sezione **Impostazioni** (globale, senza progetto) con una riga per provider.

**Fuori scope (rimandati):**
- **Modello allenabile/fine-tuning sulle analisi** → iniziativa M5+ (vedi §6). Niente training ora: manca un dataset etichettato; il prerequisito abilitante è la cattura di output validati dall'utente (feedback 👍/👎), da introdurre in una onda dedicata.
- Rotazione automatica chiavi, audit log, chiavi per-progetto/multi-tenant (M5).
- Provider arbitrari con chiave dedicata oltre ai 4 (restano accessibili via "Altro…" se la chiave è in env/OpenRouter).

**Decisioni (brainstorm):** chiavi **globali** per l'app; **cifrate a riposo**; **bottone "Testa" separato** (opt-in, niente costo al salvataggio); **3 provider attuali + Gemini**; fine-tuning rimandato.

## 2. Sicurezza / cifratura

- **`app/security/crypto.py`** — Fernet con master key risolta in quest'ordine: (1) `settings.app_encryption_key` (env `APP_ENCRYPTION_KEY`, chiave Fernet base64 urlsafe da 32 byte); (2) file `backend/.app_key` (gitignorato); (3) **genera** `Fernet.generate_key()`, la **persiste** in `backend/.app_key` con un warning a log (così sopravvive ai restart). Espone `encrypt(plaintext: str) -> str` e `decrypt(token: str) -> str`. Istanza Fernet memoizzata.
- Nuova dep **`cryptography>=42`** in `requirements.txt` (wheel binari, nessuna build nativa).
- `backend/.app_key` aggiunto a `.gitignore`. **Il plaintext della chiave non lascia mai il backend** (nessuna API lo ritorna).

## 3. Modello dati

Nuova tabella **`provider_keys`** (migrazione Alembic):
- `provider` `String` **PK** (uno tra: `anthropic`, `openai`, `openrouter`, `gemini`).
- `encrypted_key` `Text` (token Fernet).
- `created_at` / `updated_at` `DateTime(timezone=True)`.

Modello SQLAlchemy `app/models/provider_key.py`; export in `app/models/__init__.py`.

## 4. Backend

### 4.1 Risoluzione chiave e provider
- I nomi-provider gestiti coincidono con il **prefisso del model-id litellm** (`model.split("/")[0]`): `anthropic`, `openai`, `openrouter`, `gemini`. `PROVIDER_ENV` (in `app/ai/models.py`) guadagna `"gemini": "GEMINI_API_KEY"`.
- **`app/security/keys.py`** — `resolve_api_key(provider: str) -> str | None`: apre una sessione `SessionLocal`, legge `provider_keys`, **decifra**; se assente → fallback `os.environ.get(PROVIDER_ENV[provider])`; se provider sconosciuto → `None`. `configured_providers(db) -> set[str]`: provider con chiave **DB oppure env**.
- **`complete()`** (`app/ingest/ai/llm.py`): ricava il provider dal `model` e chiama `resolve_api_key`; se ottiene una chiave la passa esplicita a `litellm.completion(..., api_key=key)` (niente mutazione globale di `os.environ`); se `None`, lascia che litellm tenti la sua risoluzione da env (comportamento attuale). Import lazy di `resolve_api_key` per non accoppiare il layer all'avvio.

### 4.2 Endpoint — `app/api/settings.py` (nuovo router, prefix `/settings`)
- `GET /settings/llm-keys` → lista per i 4 provider: `{provider, label, configured: bool, source: "db" | "env" | null, hint, updated_at}`. `hint` = ultimi ~4 caratteri (`"…AB12"`) del **valore risolto lato server** (chiave DB decifrata se `source=db`, altrimenti valore env se `source=env`), mai la chiave intera; `null` se non configurato. `source`: `db` se c'è riga DB, altrimenti `env` se la env-var è presente, altrimenti `null`.
- `PUT /settings/llm-keys/{provider}` body `{key: str}` → valida `provider` ∈ set noto (422) e `key` non vuota (422) → **cifra** e upsert in `provider_keys` → `200` con lo stato del provider (come la GET, senza chiave).
- `DELETE /settings/llm-keys/{provider}` → rimuove la riga DB (resta l'eventuale fallback env) → `204`. `404` se non c'era riga DB.
- `POST /settings/llm-keys/{provider}/test` → `complete()` con un **modello cheap del provider** (`_TEST_MODEL`) e prompt minimo (es. "ping", `max_tokens` ridotto, timeout breve) → `{ok: true}` o `{ok: false, error: "<msg sintetico>"}`. Usa la chiave risolta (DB>env); `422` se il provider è sconosciuto o non ha alcuna chiave configurata. Nessuna chiave nel payload.
  - `_TEST_MODEL = {anthropic: "anthropic/claude-haiku-4-5-20251001", openai: "openai/gpt-4o-mini", openrouter: "openrouter/deepseek/deepseek-chat:free", gemini: "gemini/gemini-2.5-flash"}`.

### 4.3 Modelli curati (economici) — `app/ai/models.py`
- `available_models` diventa `available_models(db)` (o accetta il set da `configured_providers(db)`): un modello compare se `m["provider"] ∈ configured_providers(db)` → appena salvi la chiave, i modelli del provider compaiono nel selettore. `GET /ai/models` passa la sessione.
- `CURATED_MODELS` ampliata con opzioni cheap (tier `balanced`/`cheap`/`free`), provider coerente con `PROVIDER_ENV`:
  - `gemini/gemini-2.5-flash` — "Gemini 2.5 Flash · economico/veloce" (provider `gemini`, tier `cheap`).
  - `openrouter/deepseek/deepseek-chat` — "DeepSeek V3 · ottimo qualità/prezzo" (provider `openrouter`, tier `cheap`).
  - `openrouter/meta-llama/llama-3.3-70b-instruct` — "Llama 3.3 70B · open, economico" (provider `openrouter`, tier `cheap`).
  - (restano i modelli esistenti; OpenRouter = una chiave per molti modelli cheap.)

### 4.4 Qualità dell'output (vincolo utente: "modelli performanti, niente frasi incomprensibili")
- **Curatela**: si includono solo modelli **realmente capaci e coerenti** in italiano per i task dell'app (sintesi, temi, Q&A, JSON strutturato) — modelli mid/large con forte instruction-following (Gemini 2.5 Flash, DeepSeek V3, Llama 3.3 70B). **Esclusi** dalla lista curata i modelli minuscoli (≈≤8B) o free instabili che possono produrre testo sconnesso. Il tier `free` (`:free`) è usato solo per il **ping di "Testa"** (connettività), non proposto come default per l'analisi reale.
- **Difesa esistente**: `InsightGenerator` (`app/ai/insight.py`) fa **validazione schema difensiva** → un output malformato **non** raggiunge l'utente come testo incomprensibile, ma segue il path d'errore (es. 502). Vale già per insight; il principio guida anche temi/ask.
- **Default alta qualità**: il modello di default resta `settings.llm_model` (Sonnet, tier `balanced`); i tier nel selettore (`top`/`balanced`/`cheap`/`free`) segnalano esplicitamente il compromesso qualità/prezzo. I modelli cheap sono **scelte opt-in** dell'utente, non forzate.
- **Non si aggiunge** un "controllo coerenza" automatico runtime (servirebbe esso stesso un LLM, YAGNI): la garanzia è curatela + validazione schema + default solido. Il campo libero "Altro…" resta a rischio dell'utente (qualsiasi id litellm).

## 5. Frontend / UX

- Nuova sezione **Impostazioni** (icona `Settings`/ingranaggio) raggiungibile **senza progetto selezionato** (le chiavi sono globali): voce nel footer della sidebar o nella Topbar, sempre abilitata. `App.tsx` ottiene una `section` "settings" che non dipende da `projectId`.
- **`ProviderKeyRow`** per ciascun provider: etichetta + stato (`✓ configurato · fonte in-app/env` oppure "non configurato"), input password "incolla chiave", **Salva**, **Testa** (mostra ✓/✗ + errore sintetico), **Rimuovi** (se c'è riga DB). La chiave **non viene mai ri-mostrata** (solo `hint`).
- **`api.ts`:** `listLlmKeys()`, `setLlmKey(provider, key)`, `deleteLlmKey(provider)`, `testLlmKey(provider)`; tipo `LlmKeyStatus`.
- Nessuna nuova dipendenza frontend (riuso Card/Button/Input/Badge + lucide).

## 6. Testing

- **Backend pytest** (cuore, nessuna rete reale — litellm/`complete` mockati):
  - `crypto`: round-trip `decrypt(encrypt(x)) == x`; il token ≠ plaintext.
  - `keys`: `resolve_api_key` ritorna la chiave DB decifrata se presente, altrimenti l'env (fallback), altrimenti `None`; `configured_providers` = DB ∪ env.
  - endpoint `PUT` salva **cifrato** (la riga DB non contiene il plaintext) e `GET` ritorna `configured/source/hint` senza chiave; `DELETE` rimuove (404 se assente); `test` ok/ko con `complete` mockato (chiave assente → 4xx).
  - `available_models(db)` include un provider con **sola chiave DB** (no env).
  - `complete()` passa `api_key` risolto (DB>env) a litellm (litellm mockato; verifica l'argomento).
- **Frontend vitest/build**: `api.test.ts` (URL+metodi delle 4 funzioni); `ProviderKeyRow`/sezione Impostazioni verificate via `npm run build`.
- **e2e Playwright** (manuale): in Impostazioni salvo una chiave → il provider diventa "configurato (in-app)" e i suoi modelli compaiono nel selettore Insight; **Testa** gestito (✓ con chiave valida / ✗ con errore leggibile). Container ricostruito con `cryptography`.

## 7. Note di metodo / rischi

- **Master key persa** → chiavi non decifrabili: si re-inseriscono dalla UI (nessun dato critico perso; le chiavi sono rigenerabili presso i provider).
- **Accoppiamento layer**: `complete()` (layer LLM) chiamerà il resolver che tocca il DB; accettato per un tool interno (import lazy, niente dipendenza all'avvio). Il refactor pulito (passare `api_key` dai generator) è rimandato.
- **Precedenza DB>env** documentata: le installazioni con `.env` continuano a funzionare; l'in-app sovrascrive.
- **Provider name = prefisso litellm** (`gemini`, non `google`) così `model.split("/")[0]` mappa direttamente su `PROVIDER_ENV` (UI label "Google Gemini").
- **Roadmap — modello su misura:** fine-tuning/distillazione sul dominio è una direzione futura (M5+). Prerequisito: una onda "cattura feedback" (👍/👎 + correzioni sugli insight) che produca il dataset (input→output validato). Solo dopo: distillazione su un modello cheap o LoRA self-hosted → "efficiente sul dominio". Non si addestra nulla finché il dataset non esiste.

## 8. Riuso esistente (riepilogo)

- `app/ai/models.py` (`CURATED_MODELS`/`PROVIDER_ENV`/`available_models`) → modelli + provider.
- `app/ingest/ai/llm.py` (`complete`) → iniezione `api_key`.
- `app/config.py` (`settings`) → nuova `app_encryption_key`; `SessionLocal`/`get_db` → DB.
- Alembic (migrazioni esistenti) → nuova tabella.
- `InsightPanel`/`ModelSelect` (selettore modelli) → beneficiano dei nuovi modelli appena la chiave è configurata.
- shell/`App.tsx`/sidebar → nuova sezione Impostazioni.

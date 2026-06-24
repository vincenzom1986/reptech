# Ask-your-data — Q&A in linguaggio naturale sui dati

**Data:** 2026-06-24
**Branch previsto:** `ask-your-data` (off `main` @ `1f6faf9`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Permettere all'utente di **fare domande in linguaggio naturale sui dati di un progetto** ("quali temi sono cresciuti di più a febbraio?", "qual è il sentiment su Twitter?", "chi sono gli autori più negativi?") e ricevere una risposta **generata dall'LLM ma ancorata ai fatti calcolati dalle nostre funzioni** — mai numeri inventati. È il residuo flagship M4, allineato all'anima AI del prodotto.

**Decisioni (brainstorm):**
- **Ampiezza:** fatti analytics già calcolati + **slicing data/canale** estratto dalla domanda (niente SQL/query libere).
- **Interazione:** nuova sezione **"Chiedi ai dati"**, **single-shot** (ogni domanda indipendente, nessuna memoria conversazionale).

**In scope:** endpoint `POST /ask`, generatore LLM a due passaggi (estrazione filtro + risposta), `build_qa_context` ricco, sezione frontend con selettore modello.

**Fuori scope:** chat conversazionale multi-turn (futuro); query libere/text-to-SQL; persistenza dello storico Q&A (effimero); reach (nessun dato).

## 2. Architettura & flusso

Pattern coerente con `digest`→`insight`, in **due passaggi LLM attorno a un ricalcolo deterministico** (i numeri vengono sempre dai nostri calcoli):

**`POST /projects/{id}/ask`** — `question`/`model` nel body (Pydantic `AskRequest`); i filtri UI correnti `from`/`to`/`channel` come **query param** con `alias="from"` (pattern già usato in `analytics.py`: `frm: str | None = Query(None, alias="from")`) per evitare la keyword Python `from`. Nella risposta, `used_filter` è un dict con chiavi JSON `"from"/"to"/"channel"` (nessun problema lato JSON).

1. **Estrazione filtro (LLM #1):** input = domanda + elenco **canali reali** del progetto + **intervallo date** (`min/max published_at`). Output JSON `{from, to, channel}` (null ammessi).
2. **Validazione deterministica (nostro codice):** `from`/`to` ISO e *clampati* a `[date_min, date_max]` (se `from>to`, si scartano); `channel` tenuto **solo se** combacia (case-insensitive) con un canale reale → valore canonico, altrimenti `null`. Se tutto null → si usano i filtri passati dalla UI; se anche quelli null → intero progetto. Il risultato è `used_filter`.
3. **Ricalcolo digest (nostro codice):** `_fetch_rows(used_filter)`. Se **0 righe** → corto-circuito: risposta `"Nessun dato per il periodo/filtro selezionato."` + `used_filter` + caveat, **senza** la 2ª chiamata LLM. Altrimenti `build_qa_context(rows, config, taxonomy)`.
4. **Risposta (LLM #2):** domanda + `qa_context` + prompt ferreo: *"Rispondi SOLO usando questi fatti, in italiano. NON inventare numeri. Cita i numeri che usi. Se il dato non è nei fatti, dillo esplicitamente."* Coercizione difensiva (stringa).

**Risposta API:** `{answer: str, used_filter: {from,to,channel}, caveats: list[str]}`.

**Errori:** modello sconosciuto → **502** (come Onda 1); errore LLM (estrazione o risposta) → 502; progetto inesistente → 404.

## 3. Backend — componenti

- **`app/ai/ask.py`** (specchio di `insight.py`):
  - `AskGenerator` Protocol: `extract_filter(self, question: str, channels: list[str], date_min: str | None, date_max: str | None, model: str | None = None) -> dict` (chiavi `from`/`to`/`channel`, valori str|None) e `answer(self, question: str, context: dict, model: str | None = None) -> str`.
  - `LiteLLMAskGenerator` (usa `app.ingest.ai.llm.complete`, estrazione JSON con `_JSON_BLOCK`, coercizione difensiva) + `FakeAskGenerator` (test).
  - `build_qa_context(rows: list[dict], config: dict, taxonomy: list[dict] | None = None) -> dict` (funzione pura): riusa `summarize`, `post_type_breakdown` (+interazioni), `visibility_index`/`reputational_impact_index` (via `daily_visibility_components`), `sentiment_over_time`, `weekly_volume`, `detect_peaks`, e `theme_breakdown(rows, None, taxonomy, config)` solo se `taxonomy` presente. **Cap** su top autori (10) / top post (5) / temi (lista) per restare entro il budget token.
- **`app/api/ask.py`**: endpoint `POST /projects/{id}/ask` + dependency `get_ask_generator() -> AskGenerator`. Helper: canali reali (`SELECT DISTINCT channel ... WHERE channel IS NOT NULL`) e intervallo date (`SELECT min/max published_at`). Funzione pura `validate_filter(raw, channels, date_min, date_max, fallback) -> dict`. Riuso `_fetch_rows`/`_get_or_seed_config`/`_require_project` (da `app.api.analytics`) e `previous_window`/`_latest_taxonomy` se serve la tassonomia (riuso da `app.api.themes`).
- **`app/main.py`**: `include_router(ask.router)`.
- **`backend/tests/conftest.py`**: override `get_ask_generator` con `FakeAskGenerator`.

## 4. Frontend / UX

- Nuova sezione **"Chiedi ai dati"**: `Section` += `"ask"` in `Sidebar.tsx` (NAV con icona lucide, es. `MessageCircleQuestion`); titolo in `App.tsx`; branch di render.
- **`AskPanel`** (`components/ask/AskPanel.tsx`): textarea domanda + **selettore modello riusando `components/ai/ModelSelect`** (`useModelSelect`/`ModelSelect`/`ModelCustomInput`, Onda 2) + bottone "Chiedi". Alla risposta: chip **`used_filter`** ("Risposta per: 1–28 feb · TWITTER"), testo risposta (a capo preservati con `whitespace-pre-wrap`), eventuali caveats. Stati loading/error; empty-state con 2-3 domande d'esempio cliccabili.
- **`api.ts`**: `interface AskResult { answer: string; used_filter: { from: string | null; to: string | null; channel: string | null }; caveats: string[] }`; `askData(projectId, question, model?, filters?) -> Promise<AskResult>` (POST). Nessuna nuova dipendenza.

## 5. Testing

- **Backend pytest** (no LLM reale, `FakeAskGenerator` in `conftest`): endpoint ritorna `answer`+`used_filter`; `validate_filter` (canale ignoto → scartato; date fuori range → clampate; `from>to` → scartate; niente estrazione → fallback ai filtri passati → intero progetto); fetta vuota → risposta "nessun dato" **senza** 2ª chiamata (verificabile con un fake che registra le chiamate); modello sconosciuto → 502; `build_qa_context` (puro) include i fatti attesi (summary/conversation_types/indici/...).
- **Frontend vitest/build**: eventuale helper di formato `used_filter`; `AskPanel` verificato via `npm run build`.
- **e2e Playwright** (manuale, da convenzione): domanda sui 57k reali (es. "qual è il sentiment per canale?") → risposta ancorata + `used_filter` mostrato. (Container verify senza chiavi LLM → `/ask` darà 502: verificare almeno l'empty-state/sezione e l'errore gestito; la risposta reale richiede una chiave.)

## 6. Anti-allucinazione & rischi

- **I numeri non vengono mai dall'LLM:** il filtro estratto è validato deterministicamente (canale/clamp date); il digest è calcolato dalle nostre funzioni pure; il prompt di risposta vieta di inventare e impone di citare i fatti e dichiarare i buchi.
- **Trasparenza:** `used_filter` mostrato all'utente — se l'estrazione interpreta male la domanda, l'utente lo vede e può correggere coi filtri UI.
- **Estrazione errata:** un canale allucinato non supera la validazione (deve combaciare con un canale reale) → scartato; date fuori range clampate.
- **Costo/latenza:** 2 chiamate LLM per domanda (estrazione + risposta), on-demand. Futuro: parser deterministico dei mesi/canali per saltare la 1ª chiamata.
- **Domande fuori portata** (es. dati non nel digest) → la risposta dichiara "non ho questo dato" anziché inventare.

## 7. Riuso esistente (riepilogo)

- `complete(model=)` + `/ai/models` + selettore modello `ModelSelect` (Onda 1/2).
- `summarize`/`post_type_breakdown`/`indices`/`sentiment_over_time`/`weekly_volume`/`detect_peaks`/`theme_breakdown`/`interactions` → `build_qa_context`.
- `_fetch_rows`/`_get_or_seed_config`/`_require_project`/`_latest_taxonomy` (analytics/themes) → endpoint.
- pattern `InsightGenerator` (Protocol+LiteLLM+Fake+coercizione) → `AskGenerator`.
- shell/sezioni/Card → UI.

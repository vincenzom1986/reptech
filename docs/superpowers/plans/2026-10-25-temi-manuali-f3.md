# AI opzionale — Fase F3: Temi senza AI (editor manuale + parole suggerite) — Piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La pagina Temi non è più un vicolo cieco con l'AI spenta: l'utente crea e modifica i temi a mano (nome + parole chiave), aiutato da parole suggerite in modo deterministico dai testi del progetto e da un'anteprima di copertura; la generazione AI resta un bottone facoltativo con la stima del costo.

**Architecture:** Il salvataggio manuale scrive una **nuova riga `ProjectThemes`** con la stessa forma JSON del percorso AI (`[{id,name,description,keywords[]}]`) e `meta.source="manual"`: tutti i consumatori (`theme_breakdown`, `theme_network`, store `mention_theme`, lens, picchi, momentum, warmer, export) restano invariati perché leggono «l'ultima tassonomia» e usano `assign_themes` come oracolo. Le versioni di cache (`tax_ver = max(ProjectThemes.id)`) e lo store (`tax_ref` + `assignments_data_ver`) si invalidano da soli con la riga nuova. Suggerimenti e anteprima lavorano su un **campione limitato** di testi (≤ 3.000, a passo regolare sugli id) messo in cache: nessun caricamento dell'intero testo, nessuna chiamata AI.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Postgres/SQLite (pytest), React + TS (vitest, `renderToStaticMarkup`, niente jsdom). Nessuna dipendenza nuova, **nessuna migrazione**.

**Spec:** `docs/superpowers/specs/2026-10-25-ai-opzionale-design.md` (§2 riga 6, §3 riga «Temi», §4.6, §5 riga F3, §6 «Temi manuali», §9 «non cambiare la semantica di `assign_themes`»). Piano gemello per convenzioni: `docs/superpowers/plans/2026-10-25-ai-opzionale-f1-f2.md`.

## Decisioni prese leggendo il codice (vincolanti per l'esecutore)

1. **Niente migrazione.** `ProjectThemes` ha già `meta` (JSON), `model` (Text, nullable), `sample_size` (nullable). Manuale = `model=None`, `sample_size=None`, `meta={"source":"manual","edited_from": <id riga precedente o null>,"warnings":[...]}`. Riga senza `meta.source` = `"ai"` (tutte le tassonomie esistenti). DB head resta `ii9d0e1f2a3b` (verificato con `alembic heads`).
2. **Mai modificare righe esistenti.** Ogni salvataggio è una riga nuova: le tassonomie AI già presenti (proj 50, 91, …) restano intatte come storico; nessun backfill, nessun UPDATE su `project_themes`.
3. **Permessi = quelli di `POST /themes/generate`**: qualsiasi membro dell'org con accesso al progetto (`get_current_user` + `_require_project`, 404 cross-org). **Senza** `require_ai_enabled`.
4. **Id stabili:** un tema inviato con `id` presente nell'ultima tassonomia conserva `id` e `description`; un tema nuovo prende `_slug(name)` (da `app/ai/themes.py`) con suffisso `-2`, `-3`… in caso di collisione. Rinominare non cambia l'id (la lens filtra per nome: dopo un rinomina il filtro tema corrente si azzera, accettato).
5. **Ricalcolo dello store in background**, non nella richiesta: su 77k righe `rebuild_assignments` legge tutti i testi (minuti). Il PUT committa la riga, avvia `rebuild_assignments` in un thread (seam `_spawn` come `app/api/sentiment.py`, inline nei test) e risponde subito `{"rebuilding": true}`. Le letture concorrenti sono già sicure (lock `with_for_update` + ri-controllo del marker in `rebuild_assignments`). A fine ricalcolo `warmer.enqueue(project_id, "themes")`.
6. **Campione testi** (suggerimenti + anteprima): id filtrati spam/duplicati ordinati, presi a passo regolare fino a `_SAMPLE_CAP = 3000`, poi `(id, text)` solo di quelli (blocchi da 1.000). Se il progetto ha ≤ 3.000 mention il risultato è **esatto** (`exact: true`), altrimenti «stima». Cache dedicata `graph_cache.theme_sample = LruCache(4)` con chiave `(project_id, data_ver)`.
7. **Regole di validazione** (server = fonte; il frontend le replica per i messaggi immediati): 1–20 temi; nome dopo strip 1–60 caratteri, unico senza distinzione maiuscole; 1–30 parole chiave per tema dopo strip, spazi interni compressi, NFC, doppioni nello stesso tema fusi; parola 3–60 caratteri, niente caratteri di controllo/a capo; parola uguale a una voce di `STOPWORDS` (`app/metrics/insights.py`) → errore. **Avvisi** (non bloccano, restituiti e salvati in `meta.warnings`): parola = brand tracciato (`_is_brand_keyword`), parola presente in > 50% del campione (stessa soglia `_GENERIC_MAX_SHARE` di `prune_generic_keywords`), parola di 3 lettere (le AI ne usano ≥ 4), parola usata in più temi. Il percorso manuale **non scarta mai** in silenzio.
8. **Regex:** non serve nuovo codice: `_compile_matchers` fa già `re.escape` su ogni parola con `(?<!\w)…(?!\w)`, `IGNORECASE|UNICODE`. I test fissano il comportamento con caratteri speciali.

## Global Constraints

- Il percorso manuale (salva, anteprima, suggerimenti, stato) **non chiama mai** `complete()`/LiteLLM e funziona con `ai_enabled=False`.
- `assign_themes`, `_compile_matchers`, `theme_store`, `prune_generic_keywords` e `POST /themes/generate` restano **invariati** nel comportamento (si può solo importarli).
- Corpo errore 422: `{"detail": {"message": str, "errors": [{"theme": int, "keyword": str|null, "code": str, "text": str}]}}`; testi in italiano; codici: `too_many_themes`, `no_themes`, `name_empty`, `name_too_long`, `name_duplicate`, `no_keywords`, `too_many_keywords`, `keyword_too_short`, `keyword_too_long`, `keyword_invalid`, `keyword_stopword`.
- Suggerimenti e anteprima: ≤ ~2 s a freddo su 77k righe, < 0,1 s in cache; mai `_fetch_rows` sull'intero progetto.
- Evento di registro `themes.manual_save` (etichetta «Temi modificati a mano» in `app/security/audit.py`), `audit.record` DOPO il commit; detail `{project_id, tax_id, themes, keywords, edited_from}`, mai testi.
- Ogni nuova cache va aggiunta al fixture autouse `_clear_caches` di `backend/tests/conftest.py` (elenca le cache a mano).
- UI in italiano, identificatori in inglese, date con `formatDay` di `frontend/src/lib/dateIt.ts`, parola «mention», «Tema» mai «Topic». Niente commit salvo richiesta. Mai migrazioni o salvataggi sul DB live; smoke Postgres solo sul container usa-e-getta.
- Comandi: backend `cd backend && .venv/bin/python -m pytest <file> -q -o addopts=""`; Postgres `docker run -d --rm --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16` + `TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest`; frontend `cd frontend && npx vitest run && npx tsc --noEmit -p . && npm run build`. `git status` prima di iniziare (working tree condiviso).

## Review Focus

1. **Salvataggio mentre un ricalcolo è in corso** (doppio click, due utenti): due righe nuove, il secondo thread vede la tassonomia più recente; nessun doppione in `mention_theme` (UNIQUE + lock), la pagina mostra l'ultima versione.
2. **Parole con caratteri speciali o accenti** (`c++`, `(promo)`, `l'acqua`, `Città`, `#saldi`, `e-commerce`): anteprima e assegnazione contano le stesse mention; nessun 500 da regex.
3. **Tassonomia AI modificata a mano**: id conservati, `description` conservata, `meta.edited_from` = id della riga AI; la riga AI resta nel DB.
4. **Progetto grande (77k) e testi lunghi**: suggerimenti/anteprima non leggono più di `_SAMPLE_CAP` testi; la pagina non resta appesa durante il ricalcolo (stato «Applico i temi…» con polling).
5. **Pagina Temi con AI spenta e nessuna tassonomia**: si vede «Crea i temi a mano»; nessun bottone AI morto; dopo il salvataggio la pagina mostra i temi senza ricaricare il browser.

---

### Task 1: Validazione e normalizzazione pure

**Files:** create `backend/app/metrics/theme_manual.py`, `backend/tests/test_theme_manual.py`.

**Interfaces — Produces:**
- `MAX_THEMES=20, MAX_KEYWORDS=30, KW_MIN=3, KW_MAX=60, NAME_MAX=60`.
- `class ManualThemesError(ValueError)` con `.errors: list[dict]` (forma dei Global Constraints).
- `normalize_manual_taxonomy(items: list[dict], previous: list[dict] | None) -> list[dict]` → tassonomia `[{id,name,description,keywords}]` (regole 4 e 7), solleva `ManualThemesError`.
- `manual_warnings(taxonomy, tracked_brands, sample_texts) -> list[dict]` → `[{theme_id, keyword, code: "brand"|"generic"|"short"|"shared", share?}]`.

- [ ] **Step 1: test che falliscono:** ogni codice d'errore con un caso minimo; doppioni nello stesso tema fusi (`["Mutuo","mutuo "]` → `["Mutuo"]`); NFC (`"città"` → `"città"`); id conservato se presente in `previous` (anche con nome cambiato) e `description` copiata; id nuovo `_slug` con suffisso (`"Prezzi"` due volte non è possibile — nomi unici — ma `"Prezzi!"` e un id esistente `prezzi` → `prezzi-2`); nome con solo emoji → `_slug` ritorna `"tema"` → suffisso; input enorme (500 temi o parola di 10.000 caratteri) → errore, non lentezza; **parità regex**: per `["c++","(promo)","l'acqua","Città","#saldi","e-commerce"]` su testi scritti a mano, `assign_themes` trova esattamente le righe attese (e non `"ecommerce"` per `"e-commerce"`, non `"cittadino"` per `"Città"`).
- [ ] **Step 2:** FAIL. **Step 3: implementa** (importa `_slug`, `_is_brand_keyword`, `brand_terms` da `app.ai.themes`, `STOPWORDS` da `app.metrics.insights`; nessun import di LiteLLM). **Step 4:** PASS.

### Task 2: Salvataggio manuale, ricalcolo in background, stato

**Files:** modify `backend/app/api/themes.py`, `backend/app/security/audit.py`; create `backend/tests/test_themes_manual_api.py`; modify `backend/tests/conftest.py` (seam `_spawn` inline), `backend/tests/test_ai_off_invariant.py`.

**Interfaces:**
- Consumes: Task 1.
- Produces: `PUT /projects/{id}/themes/manual` body `{"themes":[{"id"?: str, "name": str, "keywords": [str]}]}` → 200 `{"tax_id", "themes", "warnings", "rebuilding": bool}`; 422 da `ManualThemesError`; 404 cross-org. `GET /projects/{id}/themes/status` → `{"has_taxonomy", "source": "ai"|"manual"|null, "store_valid": bool, "rebuilding": bool}`. In `GET /themes` `meta` aggiunge `source` e `edited_from`. `_REBUILDING: set[int]` + `_spawn(target)` seam.
- Il campione per gli avvisi «generic» arriva dal Task 3: in questo task `manual_warnings(..., sample_texts=[])` (nessun avviso «generic»); il Task 3 collega il campione.

- [ ] **Step 1: test che falliscono:**
  - `test_manual_save_creates_new_row_same_shape` (riga nuova, `model is None`, `meta.source=="manual"`, chiavi del JSON identiche a quelle di `_coerce_taxonomy`).
  - `test_manual_save_keeps_ai_row` (riga AI pre-esistente invariata, `meta.edited_from` = suo id, id dei temi conservati).
  - **Parità:** `test_manual_store_matches_oracle` (dopo il salvataggio, `load_theme_assignments` == mappa calcolata con `assign_themes` sulle stesse righe; poi `GET /themes` con store valido == con store invalidato a mano [`assignments_data_ver=None`, percorso live] — byte per byte).
  - `test_manual_save_invalidates_caches` (`GET /themes` prima e dopo: i nomi nuovi compaiono subito; idem `GET /lens/rows` riporta i nomi nuovi).
  - `test_manual_save_cross_org_404` e `test_manual_save_member_allowed` (con `raw_client` + sessioni reali, ruolo `member`, come `test_orgs`/isolamento M5.1).
  - `test_manual_save_422_body` (struttura `detail.errors`).
  - `test_manual_save_audit_event` (una riga `themes.manual_save` senza testi).
  - `test_status_rebuilding_flag` (seam `_spawn` no-op → `rebuilding True`, `store_valid False`; inline → `False/True`).
  - In `test_ai_off_invariant.py`: con `ai_off` + `llm_tripwire` salvare temi manuali e leggere `/themes/status` e `/themes` → nessuna eccezione.
- [ ] **Step 2:** FAIL. **Step 3: implementa:** valida → `ProjectThemes(..., model=None, sample_size=None, meta=...)` → commit → `audit.record` → `_spawn(lambda: _rebuild_job(project_id, row.id))` dove il job apre una sessione propria (`SessionLocal`, sovrascrivibile come `_SESSION_FACTORY` in sentiment), ricarica la riga, esce se non è più l'ultima (ne arriverà un'altra), chiama `rebuild_assignments`, poi `warmer.enqueue(project_id, "themes")`, sempre `_REBUILDING.discard` in `finally`. **Step 4:** PASS + smoke Postgres del file (lock reale).

### Task 3: Campione, parole suggerite, anteprima della copertura

**Files:** modify `backend/app/metrics/theme_manual.py`, `backend/app/metrics/graph_cache.py`, `backend/app/api/themes.py`, `backend/tests/conftest.py`; create `backend/tests/test_theme_suggest.py`.

**Interfaces — Produces:**
- `graph_cache.theme_sample = LruCache(4)`; `text_sample(db, project_id) -> tuple[list[dict], bool]` (righe `{id,text}` e `exact`), solo colonne `id`/`text`, filtri `spam IS NOT TRUE AND is_duplicate IS NOT TRUE`.
- Pura `suggest_keywords(texts, seed: list[str], exclude: set[str], limit=30) -> list[dict]` → `[{"term", "count", "share", "lift"}]`: tokenizzazione = quella di `word_cloud` (`_URL_RE`, `_MENTION_RE`, `#` tolto, `_WORD_RE`, `STOPWORDS`), testo troncato a 3.000 caratteri **solo qui**, unigrammi ≥ 4 lettere + bigrammi di parole consecutive non vuote; conteggio per documento; esclusi brand, `share > 0.5`, termini in `exclude` (parole già usate), `count < 3`. Senza `seed`: ordine per `count`. Con `seed`: solo i testi che contengono il seed (stesso matcher di `assign_themes` su una pseudo-tassonomia), ordine per `count × lift` con `lift = share_nel_sottoinsieme / share_totale`; seed esclusi.
- Pura `coverage_preview(taxonomy, texts) -> {"total": int, "classified": int, "pct": float, "themes": [{"id","name","count","pct"}]}` via `assign_themes`.
- `GET /projects/{id}/themes/suggest-keywords?seed=a,b&theme_id=&limit=30` → `{"terms", "sample_size", "exact"}` (`theme_id` = usa le parole di quel tema come seed; 422 se `limit` fuori 1–50; cache nei pannelli con `_panel_cache_key(db, "theme-suggest", pid, config, seed_norm, limit)`).
- `POST /projects/{id}/themes/manual/preview` body come il PUT → `{**coverage_preview, "warnings", "sample_size", "exact"}`; stessa validazione (422). Collega `manual_warnings(..., sample_texts)` anche nel PUT del Task 2.

- [ ] **Step 1: test che falliscono:**
  - Puri: stopword e parole < 4 escluse; bigramma `"tasso fisso"` proposto; brand tracciato escluso; parola presente nel 90% dei testi esclusa; con seed `["mutuo"]` vengono prima le parole che compaiono soprattutto insieme a «mutuo»; ordine deterministico a parità (`term` ascendente).
  - **Limite di lavoro:** `test_suggest_reads_bounded_rows` (monkeypatch `_SAMPLE_CAP=50`, 500 mention; spia con `sqlalchemy.event` "after_cursor_execute" conta le righe con colonna `text` lette ≤ 50; `_fetch_rows` sostituita con una funzione che solleva → mai chiamata).
  - `test_preview_exact_small_project` (`exact True`, `classified` == quello di `GET /themes` dopo il salvataggio della stessa tassonomia); `test_preview_sampled_flag` (cap basso → `exact False`).
  - `test_suggest_cached` (seconda chiamata: zero query su `mentions.text`).
  - Cross-org 404 su entrambi; AI spenta + `llm_tripwire` su entrambi (aggiungi a `test_ai_off_invariant.py`).
- [ ] **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS; misura una volta il tempo su 20k righe sintetiche in SQLite (scrivi il numero nel report, non nel codice).

### Task 4: API frontend e logica pura dell'editor

**Files:** modify `frontend/src/api.ts`, `frontend/src/api.test.ts`; create `frontend/src/lib/themeEditor.ts`, `frontend/src/lib/themeEditor.test.ts`.

**Interfaces — Produces:**
- `ThemesMeta.source?: "ai" | "manual"`, `edited_from?: number | null`; `saveManualThemes(pid, themes)`, `previewManualThemes(pid, themes)`, `suggestThemeKeywords(pid, {seed?, themeId?, limit?})`, `getThemesStatus(pid)`; su 422 l'errore porta `detail.errors` (estendi il pattern di `errorText`).
- `lib/themeEditor.ts`: `type EditorTheme = {key: string; id?: string; name: string; keywords: string[]}`; `editorReducer(state, action)` con `load` (da `Theme[]`), `add_theme`, `remove_theme`, `rename`, `add_keywords` (testo diviso su virgola/a capo, strip, doppioni fusi senza distinzione maiuscole), `remove_keyword`; `validateEditor(state) -> {ok: boolean; errors: {key, keyword?, text}[]}` con le stesse costanti del Task 1 (tranne stopword: solo server); `toPayload(state)`; `coverageText(p)` → «Con queste parole chiave classifichi il 42% delle mention» (esatto) / «… circa il 42% delle mention (stima su 3.000 mention)» (campione), percentuali con `formatInt`/`pct` esistenti; `serverErrorsToEditor(errors, state)` mappa l'indice del tema sulla `key`.
- [ ] **Step 1: test vitest** per ogni azione del reducer, ogni messaggio di validazione, le due frasi di copertura, payload senza `key`, `api.test.ts` per URL/metodo/corpo dei 4 client. **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS + `tsc`.

### Task 5: Componente `ThemeEditor`

**Files:** create `frontend/src/components/themes/ThemeEditor.tsx`, `frontend/src/components/themes/ThemeEditor.test.tsx`.

**Interfaces:** `ThemeEditor({projectId, initial: Theme[] | null, onSaved(): void, onCancel(): void})`.
- Righe tema: campo nome, chip parole chiave (rimuovibili, `aria-label` «Togli la parola X»), campo «Aggiungi parole (separate da virgola)», bottone «Suggerisci parole» (chiama `suggestThemeKeywords` con le parole del tema come seed; chip cliccabili «+ termine · N mention»); in cima «Parole frequenti nel progetto» (suggerimenti senza seed) per partire da zero; «Aggiungi tema»; «Anteprima copertura» (bottone, niente chiamata a ogni tasto) con totale + per tema + avvisi in italiano («“banca” compare nel 63% delle mention: il tema diventerà molto ampio»); «Salva temi» disabilitato se `validateEditor` non è ok; dopo il salvataggio messaggio `role="status"` «Applico i temi a tutte le mention…» con polling di `getThemesStatus` ogni 2 s (stop su `store_valid`, timeout 10 minuti con messaggio e «Riprova»), poi `onSaved()`. Nota fissa: «Nessuna AI: i temi assegnano le mention che contengono almeno una parola chiave (parola intera, maiuscole indifferenti).»
- [ ] **Step 1: test** con `renderToStaticMarkup`: stato iniziale con `initial` (nomi e chip presenti), stato vuoto (un tema vuoto + titolo «Crea i temi a mano»), nessuna stringa «AI» tranne la nota «Nessuna AI». **Step 2:** FAIL. **Step 3: implementa** (primitivi `ui/` esistenti; niente interattivi annidati). **Step 4:** PASS + build.

### Task 6: Stato vuoto, «Modifica a mano», provenienza

**Files:** modify `frontend/src/components/themes/ThemesPanel.tsx`, `ThemeBuildInfo.tsx`, `frontend/src/components/lens/sections/TemiSection.tsx`; create `frontend/src/components/themes/ThemesPanel.test.tsx` (o estendi un test esistente).

- Stato vuoto (`needs_generation`): card con due strade — primaria `Button` «Crea i temi a mano» (sempre visibile) e secondaria l'`AiAction` esistente con etichetta «Genera con l'AI» e `variant="outline"` (stima di costo invariata); con AI spenta frase «L'AI è spenta: puoi creare i temi a mano oppure accenderla in Collegamenti → Chiavi dei modelli AI.» (usa l'hook/stato AI già esistente in `lib/aiStatus`).
- Con temi: bottone outline «Modifica a mano» accanto al selettore AI → apre `ThemeEditor` con `initial = data.themes`. Riga meta: `source==="manual"` → «Creati a mano il {formatDay}»; altrimenti «Generati con l'AI · {model} · {formatDay}» (sostituisce `toLocaleDateString`).
- `ThemeBuildInfo`: voce «Generazione» per i manuali → «Temi e parole chiave scelti a mano{edited_from ? ", partendo da una mappa generata con l'AI" : ""}.»; le avvertenze salvate (`meta.warnings`, esposte da `GET /themes`) al posto di «Parole chiave scartate».
- Dopo `onSaved`: ricarica i temi (`setReload`) e chiama la prop nuova facoltativa `onThemesChanged?.()`; in `TemiSection` collegala al ricaricamento delle righe lens se `LensWorkspace` lo espone, altrimenti aggiungi lì un `reload` minimale (il banner «senza tema» deve aggiornarsi).
- [ ] **Step 1: test** `renderToStaticMarkup` di stato vuoto con AI spenta (c'è «Crea i temi a mano», non c'è «Genera con l'AI») e accesa (ci sono entrambi), riga meta manuale vs AI. **Step 2:** FAIL. **Step 3: implementa.** **Step 4:** PASS + `tsc` + build.

### Task 7: Chiusura

- [ ] Suite backend intera SQLite **e** Postgres usa-e-getta (`TEST_DATABASE_URL`), vitest + `tsc` + build. Nessun test esistente indebolito (in particolare parità temi, `test_ai_off_invariant`, `test_themes*`).
- [ ] Smoke sul container Postgres usa-e-getta: progetto sintetico da 20k righe, salva temi manuali, misura PUT (deve rispondere < 1 s), tempo del ricalcolo, suggerimenti/anteprima a freddo e in cache.
- [ ] Prova visiva con Playwright su stack di verifica (`docker-compose.verify.yml`, porte 8001/5433) su un **progetto di prova**: crea da zero, modifica, anteprima, AI spenta. **Mai** salvare temi manuali sui progetti live (50, 91, …) senza un sì esplicito di Vincenzo: creerebbe una nuova versione che sostituisce quella AI nella pagina.
- [ ] `scripts/layout_audit.py` su Temi (0 sovrapposizioni a 1440/1024/800) e controllo axe dell'editor.
- [ ] Aggiorna `CLAUDE.md`/`AGENTS.md` con un bullet «F3 Temi senza AI» (decisioni 1–8, misure). Niente commit senza richiesta.

## Rischi

- **Ricalcolo lungo** su progetti grandi: mitigato dal thread + polling; nel frattempo le altre pagine possono fare self-heal in parallelo (serializzato dal lock, nessun dato sbagliato, solo attesa).
- **Anteprima su campione** diversa dal risultato finale di qualche punto: dichiarato («stima su N mention»); esatta sotto 3.000 mention.
- **Rinomina** azzera il filtro tema della lens (filtra per nome): accettato, documentato.
- **RAM:** il campione in cache pesa ~15 MB per progetto (4 voci max) sulla VM da 3,6 GB: accettabile; non aumentare il cap senza misura.

## Decisioni ancora aperte (con default proposto)

1. **Chi può salvare temi manuali** — default: come la generazione AI (ogni membro). Alternativa: solo admin/owner (`require_role("admin")`).
2. **Cancellare tutti i temi** — default: non previsto (422 «almeno un tema»); si torna all'AI con «Genera con l'AI».
3. **Parole di 3 lettere** — default: ammesse con avviso (il percorso AI ne vuole ≥ 4).

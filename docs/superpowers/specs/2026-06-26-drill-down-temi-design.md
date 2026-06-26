# Drill-down sui cluster (onda ③ di 5 feedback test)

**Data:** 2026-06-26
**Branch previsto:** `drill-down-temi` (off `main` @ `5902cc4`)
**Stato:** design approvato in brainstorm, in attesa di review utente → piano

## 1. Obiettivo e scope

Terza onda dei feedback dal test utente (#4 + #5): cliccando un **tema** o un **segnale debole** nella sezione Temi, vedere le **conversazioni** (mention) che compongono quel cluster. Nel modello dati un *segnale debole* è un tema con `weak_signal.is = true`, quindi il drill-down è lo stesso meccanismo per entrambi.

**In scope:** endpoint backend per le mention di un tema (efficiente, rispetta i filtri), pannello frontend inline sotto la card.

**Fuori scope (onde successive / separate):** la **perf del caricamento della lista Temi** (`GET /themes` lento) — è un problema diverso (match testuale word-boundary su 57k, regex SQL non portabile su SQLite) e va affrontato a parte; ④ spiegazione picchi indici; ⑤ confronto brand. Niente paginazione oltre il cap (per ora "primi 50 per data").

**Decisioni (brainstorm):** drill-down **inline** (pannello a scomparsa sotto la card); ③ = **solo drill-down**; efficienza via **pre-filtro SQL `ILIKE` (superset) + filtro Python word-boundary** (parità + portabilità).

## 2. Architettura (efficienza + parità)

> **Pre-filtro SQL ampio, conferma esatta in Python.** L'assegnazione tema→mention è un match a **confini di parola** (`_compile_matchers` in `app/metrics/themes.py`: regex `(?<!\w)(?:kw…)(?!\w)`), che `ILIKE '%kw%'` da solo NON replica (matcherebbe sottostringhe: "venice" per "eni"). Quindi: in **SQL** si filtra con `text ILIKE` sulle keyword del tema → **candidati** (un superset, poche migliaia di righe, non 57k); in **Python** si applica il matcher word-boundary del tema sui soli candidati → match **esatti**, identici a quelli che producono i conteggi del tema. `ILIKE` è portabile (Postgres + SQLite via SQLAlchemy `.ilike()`), quindi i test girano su SQLite.

## 3. Backend

- **Helper puro** in `app/metrics/themes.py`: `mentions_for_theme(rows: list[dict], theme: dict) -> list[dict]` — applica `_compile_matchers([theme])` e ritorna le righe il cui `text` matcha (confine di parola, case-insensitive). Riusa la logica di `assign_themes` (parità garantita).
- **Endpoint** `GET /projects/{project_id}/themes/{theme_id}/mentions` in `app/api/themes.py`:
  - `_require_project`; ultima tassonomia via `_latest_taxonomy`; se assente → **404** (nessun tema da drillare). Trova il `theme` con `id == theme_id` nella tassonomia; se assente → **404**.
  - **SQL candidati**: `select(colonne servite).where(project_id, [from/to/channel come _fetch_rows], or_(text ILIKE '%kw1%', …, text ILIKE '%kwN%'))`. Colonne: `id, author_handle, text, channel, sentiment, published_at, url`. Le keyword vanno **escapate** per `LIKE` (`%`, `_`, `\`). Se il tema non ha keyword → lista vuota.
  - **Filtro Python**: `mentions_for_theme(candidati, theme)` → `total = len(match)`; ordina per `published_at` **desc** (None in coda); prendi i **primi 50** (`_MENTIONS_CAP = 50`).
  - Ritorna `{ "theme_id": str, "theme_name": str, "total": int, "mentions": [ {id, author_handle, text, channel, sentiment, published_at(ISO|null), url} ] }`.
- Riusa il filtro data/canale di `_fetch_rows`/`_summary_where` (stessa semantica UTC). Nessuna migrazione, nessuna dipendenza, funzioni pure esistenti intatte.

## 4. Frontend

- **`api.ts`**: `interface ThemeMention { id; author_handle; text; channel; sentiment; published_at; url }` e `interface ThemeMentionsResult { theme_id; theme_name; total; mentions: ThemeMention[] }`; funzione `getThemeMentions(projectId, themeId, filters) -> Promise<ThemeMentionsResult>` (URL `/projects/{id}/themes/{themeId}/mentions${qs(filters)}`).
- **`ThemeMentions`** (nuovo componente, `components/themes/ThemeMentions.tsx`): dato `{projectId, themeId, filters}`, al mount fa `getThemeMentions`, mostra **loading** (skeleton/righe), poi un elenco compatto delle mention (autore · testo troncato · canale · **chip sentiment** via `lib/sentimentTone` esistente · data) con header "**N di {total} conversazioni**"; empty-state se 0.
- **`ThemeCard`** e **`WeakSignals`**: la card/riga diventa cliccabile (cursor-pointer + aria). Lo stato "tema aperto" vive nel `ThemesPanel` (un solo `openThemeId` per volta): cliccando una card si imposta/azzera `openThemeId`; quando una card è aperta, sotto di essa (o subito dopo la griglia) si renderizza `<ThemeMentions projectId themeId={openThemeId} filters />`. Ricliccare richiude.
  - Per i **segnali deboli** (`WeakSignals`) stesso comportamento: cliccando un segnale si apre lo stesso pannello `ThemeMentions` per quel `theme_id`.
- I filtri correnti (`filters`) sono passati al drill-down → coerenza con la vista.

## 5. Testing

- **Backend pytest:**
  - `mentions_for_theme` (puro): tema con keyword `["eni"]` → matcha "che eni oggi" e "ENI spa" ma **non** "venice"/"genius" (confine di parola, case-insensitive); cap non applicato qui (lo fa l'endpoint); tema senza keyword → `[]`.
  - endpoint: seed progetto + tassonomia (1 tema con keyword) + mention (alcune che matchano, alcune no, alcune con sottostringa-falsa) → `GET …/themes/{id}/mentions` → 200, `total` corretto, `mentions` solo i match veri, ordinate per data desc, cap 50 rispettato (seed >50 per verificarlo); `404` se tassonomia assente o `theme_id` inesistente; rispetta `?from/to/channel`.
- **Frontend vitest/build:** `api.test.ts` per `getThemeMentions(7, "eni", {channel:"x"})` → URL `/api/projects/7/themes/eni/mentions?channel=x`; `ThemeMentions`/`ThemeCard`/`WeakSignals` verificati via `npm run build`.
- **e2e Playwright (quando Docker risale):** in Temi (project 9 con tassonomia), click su un **tema** → si apre il pannello con le conversazioni di quel tema; click su un **segnale debole** → idem; ricliccare richiude; i match sono coerenti col tema (no falsi positivi di sottostringa).

## 6. Note di metodo / rischi

- **Parità del match:** il filtro Python usa esattamente `_compile_matchers([theme])` di `assign_themes` → le mention mostrate sono lo stesso insieme che genera il `volume` del tema (sotto gli stessi filtri). `total` può differire da `theme.volume` perché quest'ultimo è sull'intero progetto senza filtri UI — corretto.
- **Efficienza:** `ILIKE` riduce 57k → candidati (le righe che contengono la sottostringa); il filtro Python gira solo su quelli. Cap 50 sull'output. Niente full-scan in Python su 57k.
- **Escaping LIKE:** le keyword vanno escapate (`%`/`_`/`\`) prima dell'`ILIKE` per evitare wildcard accidentali; `.ilike(pattern, escape="\\")`.
- **Cap fisso 50, "primi per data":** niente paginazione ora; se servirà, onda successiva.
- **Keyword vuote / tema senza keyword:** ritorna `mentions: []`, `total: 0` (nessun candidato).

## 7. Riuso esistente

- `_compile_matchers`/`assign_themes` (`app/metrics/themes.py`) → match esatto.
- `_latest_taxonomy` (`app/api/themes.py`), `_require_project` (`app/api/analytics.py`), filtro data/canale di `_fetch_rows`/`_summary_where` → endpoint.
- `lib/sentimentTone` (chip), pattern `MentionsTable`/`Skeleton` → UI del pannello.
- `ThemeCard`/`WeakSignals`/`ThemesPanel` → integrazione drill-down.

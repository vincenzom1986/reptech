# Brand tracciati per progetto — Design

**Data:** 2026-07-03
**Branch:** `tracked-brands` (off `main` @e0c2ebf)
**Contesto:** l'utente analizza un cliente/brand per progetto (es. ADM) e vuole focalizzare TUTTA la dashboard sui post che lo citano. Esistono già "Chiedi ai dati" (LLM) e "Confronto brand" (nomi digitati a mano, onda 5); manca il focus persistente e globale.

## Decisioni (brainstorming, approvate dall'utente)
1. **Brand = nome + keyword/alias** (es. ADM → `adm, agenzia dogane, dogane e monopoli, @admgov`), match a **parola intera** case-insensitive.
2. **UI = filtro globale + confronto**: chips "Tutti | ADM | …" nella barra filtri della Dashboard (tutti i pannelli si ricalcolano sul subset) + pannello "Confronto brand" precompilato coi brand tracciati (match sulle keyword, non solo sul nome).
3. **Scope MVP**: il filtro brand copre la **Dashboard** (summary, indici e pannelli lazy che condividono i filtri: wordcloud, entità, momentum, peak-*). **Fuori**: export/ask/temi (follow-up dichiarato, stesso percorso di `exclude_spam` che arrivò lì in seconda battuta), sezioni per-brand complete.

## Architettura del filtro (scelta implementativa)
Il summary di produzione è interamente SQL (`sql_summary`, ~20 pannelli con mirror puri usati come oracoli di parità). Duplicare una composizione pura per il percorso filtrato = tanta superficie e parità fragile. Scelta più semplice e robusta:

**Brand → lista ID a monte.** Una funzione risolve il brand in `list[int]` di mention id UNA volta per request:
```
resolve_brand_ids(db, project_id, config, brand_name) -> list[int] | None
```
- `brand_name` assente/vuoto → `None` (nessun filtro, percorso attuale INVARIATO).
- Brand non presente in config → **422** ("Brand non configurato").
- Altrimenti: `SELECT id, text FROM mentions WHERE project_id=…` → matcher puro sulle keyword → lista id (anche vuota).

La lista entra come **condizione aggiuntiva `Mention.id.in_(ids)`** nei due chokepoint esistenti:
- `_summary_where`/`conds` (lato SQL: summary, indici, peak-context) — tutti i ~20 pannelli funzionano invariati, una sola condizione in più;
- `_fetch_rows` (lato puro: wordcloud, entità, momentum, insight digest se in scope) — stessa condizione SQL, niente filtro post-fetch.

**Parità assoluta per costruzione**: entrambi i percorsi consumano la STESSA lista di id prodotta dall'unico matcher Python. Lista vuota → `in_([])` → pannelli vuoti (UX corretta: "nessun post per questo brand"). Gli altri filtri (periodo/canale/spam/duplicati) si compongono in AND come oggi.

**Nota perf (accettata, documentare)**: la lista id viaggia come parametri nelle query; su subset enormi (>~30k id) le query si appesantiscono (limite parametri Postgres 65k; SQLite moderno 32k — i test usano dataset piccoli). Il caso d'uso reale è un brand = frazione del progetto (ADM: 3.3k/3.4k). Nessun gate nell'MVP; annotare come limite noto.

## Componenti

### 1. Motore di match — RIUSO di `assign_themes` (nessun matcher nuovo)
Verificato sul codice: `themes.assign_themes` compila già `(?<!\w)(?:kw|…)(?!\w)` con `re.IGNORECASE|re.UNICODE` ed `re.escape` (themes.py:46-49) — ESATTAMENTE la semantica voluta (parola intera, "adm"≠"admin", @handle ok, multi-parola letterale). E `brand_comparison` già matcha via `assign_themes` trattando ogni brand come "tema" a 1 keyword. Quindi: **un solo motore di match** per temi, confronto e filtro brand — coerenza per costruzione. In `brands.py` si aggiunge solo `_as_entries(brands)` (normalizza `list[str] | list[{name,keywords}]` in entries per assign_themes).

### 2. Config — `tracked_brands` in index-config (nessuna migrazione)
Campo nuovo nel blob di progetto già esistente (dove vivono `peak_sensitivity`, `influencer_weights`, `weak_signal`):
```json
"tracked_brands": [{"name": "ADM", "keywords": ["adm", "agenzia dogane", "dogane e monopoli", "@admgov"]}]
```
`_validate_config`: assente→ok (retro-compat); se presente: lista (cap **10**), ogni voce dict con `name` str non vuota (unica, case-insensitive) e `keywords` lista di str non vuote (≥1, cap 20 l'una). 422 su violazioni.

### 3. Backend — `resolve_brand_ids` + threading `brand`
- `resolve_brand_ids` in `app/metrics/brands.py` (db-aware, riusa `brand_matcher`).
- Param `brand: str | None = Query(None)` sugli endpoint Dashboard: `analytics_summary`, `analytics_indices`, `analytics_wordcloud`, `analytics_entities`, `analytics_momentum`, `interaction-peak`, `sentiment-peak`, `peak-summary`. Ognuno: risolve ids → passa la condizione al proprio where-builder (`_summary_where`/`conds`/`_fetch_rows` guadagnano un param opzionale `ids: list[int] | None`).
- `theme-network`/temi, export, ask: NON toccati (fuori scope MVP; il param non esiste lì).

### 4. Confronto brand tracciati — NUOVO pannello deterministico (correzione dal codice)
Realtà verificata: oggi il confronto brand vive SOLO dentro "Chiedi ai dati" (i brand li estrae l'LLM dalla domanda libera in `POST /ask`; NESSUN input manuale). Per mantenere la promessa ("SoV/sentiment a colpo d'occhio senza digitare") si aggiunge:
- `brand_comparison(rows, brands)` esteso ad accettare anche `[{name, keywords}]` via `_as_entries` (input di soli nomi = comportamento attuale, retro-compat per ask.py).
- **Nuovo endpoint lazy deterministico** `GET /projects/{id}/analytics/brand-comparison` (filtri standard, NIENTE LLM): carica `tracked_brands` dalla config (vuota → 422 "Nessun brand tracciato"), `_fetch_rows` → `brand_comparison` → `{"brands": [...]}`.
- **Frontend**: markup del confronto ESTRATTO da `AskPanel` (blocco righe 73-106) in componente riusabile `BrandComparisonTable` (AskPanel lo riusa, zero duplicazione) + nuovo pannello lazy `TrackedBrands` in Dashboard (bottone, pattern WhatsChanging) che chiama il nuovo endpoint. Ask resta invariato nel comportamento.

### 5. Frontend
- `AnalyticsFilters` guadagna `brand?: string`; `qs()` appende `&brand=` (encodeURIComponent). Stato a livello App come gli altri filtri.
- **Chips brand** nella barra `Filters` della Dashboard: "Tutti" + un chip per brand tracciato (dalla config, fetch `index-config` già esistente o esteso); visibili SOLO se `tracked_brands` non vuoto. Chip attivo evidenziato; cambio brand → refetch (stesso meccanismo degli altri filtri).
- **SettingsPanel** (sezione nuova "Brand tracciati", role-gated admin/owner come il resto): righe nome + keywords (input testo, virgole), aggiungi/rimuovi, "Salva" → PUT index-config. Copy: "I post che citano una keyword (parola intera) contano per il brand."

## Error handling / edge cases
- Brand sconosciuto nell'URL → 422 (non 500); frontend: chip inesistente non selezionabile (config è la fonte).
- Brand senza match → dashboard vuota coerente (stati empty già esistenti nei pannelli).
- Keyword con caratteri regex (`.`/`+`) → `re.escape` (letterali).
- Config senza `tracked_brands` → nessun chip, nessun param, percorso identico a oggi (retro-compat totale).
- Un post che cita 2 brand conta per entrambi (filtri indipendenti; come brand_comparison).

## Testing
- **Puro**: `brand_matcher` (parola intera: "adm" non matcha "admin"; case-insensitive; multi-parola "agenzia dogane"; "@admgov" a inizio/mezzo stringa; escape regex; keyword vuote ignorate).
- **Config**: `_validate_config` accetta/rifiuta (assente ok; cap 10; nome duplicato; keywords vuote → 422 via PUT).
- **Endpoint**: summary con `brand=` → total_mentions = solo righe che matchano; `brand` sconosciuto → 422; senza `brand` → byte-identico a prima (no-regression); brand senza match → pannelli vuoti/zero. Entità/wordcloud con brand → subset. Cross-org 404 invariato.
- **Confronto**: `brand_comparison` con keywords (alias conta, nome-solo retro-compat); endpoint `tracked=1`.
- **SMOKE POSTGRES obbligatorio** (nuova condizione `in_` su query esistenti + GROUP BY: da esercitare su Postgres reale).
- **Frontend**: vitest su `qs` con brand + api test; build. NIENTE component-test.
- **Live (ADM)**: configuro ADM coi 4 alias → chip "ADM" → dashboard ~3.3k post, sentiment/entità coerenti; "Tutti" → identica a prima.

## Scope
**In:** matcher puro · config tracked_brands validata · resolve_brand_ids + threading su 8 endpoint Dashboard · chips filtro · SettingsPanel sezione brand · confronto precompilato con keywords.
**Fuori:** export/ask/temi col filtro brand (follow-up); sezioni per-brand; suggerimento automatico keyword (LLM); >10 brand; gate perf su subset enormi (limite noto documentato).

## Open questions
Nessuna (definizione, UI, scope e architettura id-list decisi).

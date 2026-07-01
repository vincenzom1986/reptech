# Interazioni-picco spiegato (deterministico) — Design

**Data:** 2026-07-02
**Branch:** `interaction-peak` (off `main` @ 66b4c65)
**Contesto:** 1ª ondata di "Picchi spiegati" (le successive: indici, sentiment).

## Goal
Sotto il pannello "Interazioni nel tempo" spiegare **la settimana di picco** (marker max) in modo **deterministico**: spaccato per tipo (like/commenti/condivisioni), **post più interagito con link** (per capire subito il motivo), tema e sottotema. Nessun LLM, nessuna migrazione.

## Contesto (infra esistente)
- `InteractionsOverTime({data})` (AreaChart di `weekly_interactions` + marker `minMax` max). Non riceve projectId/filters.
- `peak_context`/`_peak_week_rows` in `sql_summary.py`: `_peak_week_rows(db,conds,week_start,week_end,limit)` seleziona SOLO `text,sentiment,published_at` (strip tz → isoformat naive). `_top_theme(rows,taxonomy,name_by_id)` → nome tema dominante (assign_themes; fallback word_cloud top term). `_summary_where(project_id,frm,to,channel,exclude_spam,exclude_duplicates)`, `_week_end(week_start)`, `_load_taxonomy(db,pid)`.
- Ibrido `interactions(row)` in `aggregate.py` (likes+comments+shares se ≥1 componente non-None, else engagement); `_num` coercizione.
- `assign_themes(rows,taxonomy)` + keyword-match regex word-boundary (come i subnodes del grafo) in `themes.py`. `word_cloud` in `insights.py`.
- `Mention` ha `url`, `author_handle`, `likes/comments/shares` (in `_MENTION_COLUMNS`).
- Ciclo import: `themes` importa da `insights`/`aggregate`; `insights` NON importa `themes` → la nuova pura che usa `assign_themes` va messa in **`themes.py`** (non insights).

## Decisioni (brainstorming)
1. **Solo interazioni-picco** in quest'ondata (indici/sentiment dopo, riusano l'infra).
2. **Deterministico**, NO LLM. Il **link al post più interagito** è l'elemento centrale ("capire il motivo del picco in modo rapido").
3. Concentrazione = quota % del top post sul totale → "dominato da 1 post" vs "diffuso" (lo phrasing è frontend).
4. Sottotema = keyword più frequente del tema dominante (word-boundary, come i subnodes).

---

## Componenti

### 1. Backend — pura `interaction_peak` (`app/metrics/themes.py`)
```python
def interaction_peak(rows: list[dict], taxonomy, name_by_id) -> dict:
    if not rows:
        return {"total": 0, "likes": 0, "comments": 0, "shares": 0, "top_post": None, "theme": None, "subtheme": None}
    likes = round(sum(_num(r.get("likes")) for r in rows))
    comments = round(sum(_num(r.get("comments")) for r in rows))
    shares = round(sum(_num(r.get("shares")) for r in rows))
    total = round(sum(interactions(r) for r in rows))
    top = max(rows, key=lambda r: interactions(r))
    top_int = round(interactions(top))
    top_post = {
        "author_handle": top.get("author_handle") or "(sconosciuto)",
        "text": (top.get("text") or "")[:140],
        "url": top.get("url"),
        "interactions": top_int,
        "share_pct": round(top_int / total * 100, 1) if total else 0.0,
    }
    theme = None; subtheme = None
    if taxonomy:
        by_theme, _ = assign_themes(rows, taxonomy)
        best = max(by_theme, key=lambda tid: len(by_theme[tid])) if by_theme else None
        if best is not None and by_theme.get(best):
            theme = name_by_id.get(best, best)
            t = next((x for x in taxonomy if x["id"] == best), None)
            trows = by_theme[best]
            best_cnt = 0
            for kw in (t.get("keywords") or []) if t else []:
                if not kw:
                    continue
                pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)
                c = sum(1 for r in trows if pat.search(r.get("text") or ""))
                if c > best_cnt:
                    best_cnt = c; subtheme = kw
    if theme is None:
        wc = word_cloud(rows, top_n=1)
        theme = wc[0]["term"] if wc else None
    return {"total": total, "likes": likes, "comments": comments, "shares": shares,
            "top_post": top_post, "theme": theme, "subtheme": subtheme}
```
- Import in `themes.py` da estendere: `interactions` (da `aggregate`), `word_cloud` (da `insights`). `re`/`assign_themes` già presenti.

### 2. Backend — fetch + wrapper (`app/metrics/sql_summary.py`)
- `_interaction_peak_rows(db, conds, week_start, week_end)`: come `_peak_week_rows` ma seleziona `text, sentiment, published_at, likes, comments, shares, author_handle, url` (strip tz su published_at → isoformat naive). Nessun `limit` (la settimana di picco è delimitata; per sicurezza si può capare con `_THEME_SAMPLE_CAP`, ma il calcolo interazioni deve essere sul TOTALE → **niente limit** sulle somme; scelta: nessun limit).
- `interaction_peak_context(db, project_id, week_start, frm, to, channel, exclude_spam=True, exclude_duplicates=True) -> dict` (specchio di `peak_context`): `conds=_summary_where(...)`; `rows=_interaction_peak_rows(db,conds,week_start,_week_end(week_start))`; `taxonomy,name_by_id=_load_taxonomy(...)`; `return interaction_peak(rows, taxonomy, name_by_id)`. Import `interaction_peak` da `themes`.

### 3. Backend — endpoint (`app/api/analytics.py`)
`GET /projects/{id}/analytics/interaction-peak?week_start=&from=&to=&channel=&exclude_spam=&exclude_duplicates=`: `_require_project` (404 cross-org); `week_start` non-ISO → 422 (come peak-summary); ritorna `{"week_start": week_start, **interaction_peak_context(...)}`. Lazy (chiamato dal pannello), **nessun LLM**.

### 4. Frontend — tipo + fetch + pannello
- `api.ts`: `InteractionPeak {week_start; total; likes; comments; shares; top_post: {author_handle; text; url: string|null; interactions; share_pct} | null; theme: string|null; subtheme: string|null}`; `fetchInteractionPeak(projectId, weekStart, filters) -> InteractionPeak` (GET, `&filtri`).
- `InteractionsOverTime`: firma estesa `({data, projectId, filters})`. Sotto il grafico, se `data.length>0`, calcola la settimana di picco (`minMax(data,"interactions","week_start").max.label`) e **auto-carica** (`useEffect`) `fetchInteractionPeak`; mostra un box: titolo "Picco: {settimana}"; riga spaccato "Like {n} · Commenti {n} · Condivisioni {n}"; **"Post più interagito: @{autore} — «{testo…}» · {interactions} interazioni ({share_pct}% del totale)"** con **link** ("apri", `href=url`, `target=_blank`, `rel="noopener noreferrer"`) se `url`; riga "Tema: {theme} · Sottotema: {subtheme}" (omessa se null). Stato loading/errore minimale (errore→box nascosto). Cache per mount (un solo fetch).
- `Dashboard`: passa `projectId={projectId} filters={filters}` a `<InteractionsOverTime>`.

## Data flow
InteractionsOverTime monta → calcola la settimana di picco dai `data` → `fetchInteractionPeak(projectId, peakWeek, filters)` → endpoint → `interaction_peak_context` (fetch settimana + calcolo puro) → box deterministico col link al top post. Nessun LLM; una sola query leggera (una settimana).

## Error handling / edge cases
- Settimana di picco vuota (raro: è il max) → `interaction_peak` ritorna shape a zero / `top_post=None` → il pannello mostra "Nessun post interagito nel picco" (o omette la riga top-post).
- `total==0` (tutti a 0 interazioni) → `share_pct=0`, top_post comunque il primo (interactions 0). Il frontend può dire "nessuna interazione".
- `url` assente sul top post → mostra autore/testo senza link.
- No taxonomy → `theme` = top word-cloud term, `subtheme=None`.
- `data` vuoto → nessun pannello (come oggi l'empty state del grafico).

## Testing
- **Pura `interaction_peak`** (`tests/`): rows con componenti misti + un top post chiaro + taxonomy → asserisce likes/comments/shares/total, `top_post` (autore/testo troncato/url/interactions/share_pct), `theme`/`subtheme` (keyword più frequente). Non tautologico (share_pct < 100 con più post; top corretto). Caso rows vuote → shape a zero/top_post None. No-taxonomy → theme da word_cloud, subtheme None.
- **Endpoint** (via `client`, DB): seed settimana con post a interazioni diverse → GET interaction-peak → 200 con lo spaccato + top post atteso; `week_start` non-ISO → 422; progetto altra org → 404; settimana vuota → shape "no data".
- **SMOKE POSTGRES OBBLIGATORIO** (nuovo fetch `_interaction_peak_rows` + datetime; driver `postgresql+psycopg://` v3, throwaway :5544): l'endpoint/pura girano identici su Postgres.
- **Frontend** `api.test.ts`: `fetchInteractionPeak` costruisce l'URL giusto (`/analytics/interaction-peak?...week_start=…`). NIENTE component-test (no jsdom) → `npm run build` + smoke live.
- **Live smoke** (proj 44): il pannello sotto Interazioni-nel-tempo mostra il picco (settimana 2026-03-16 dal wave precedente), lo spaccato tipo, il post più interagito col link, tema/sottotema.

## Scope
**In:** pura `interaction_peak` + `interaction_peak_context` + endpoint + tipo/fetch frontend + pannello in `InteractionsOverTime` (auto-load, link al top post) + props Dashboard.
**Fuori:** indici e sentiment (ondate 2-3); "Cosa si dice" LLM per le interazioni (rimandato); grafici/torte; configurazione soglia concentrazione da UI.

## Open questions
Nessuna (deterministico, top-post-con-link centrale, sottotema=keyword, auto-load — risolti in brainstorming).

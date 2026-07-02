# Sentiment-picco spiegato (deterministico, box completo) — Design

**Data:** 2026-07-02
**Branch:** `sentiment-peak` (off `interaction-peak` @ f2b7dda)
**Contesto:** 2ª ondata di "Picchi spiegati" (1ª = interazioni-picco su `interaction-peak`; 3ª = indici, dopo).

## Goal
Portare le 2 card ▲/▼ del pannello "Sentiment nel tempo" allo stesso livello del box interazioni-picco: oltre a Tema + "Cosa si dice" (LLM, già presenti), mostrare in modo **deterministico** il **sottotema** e il **post rappresentativo con link** della settimana estrema per quella polarità — per capire subito "di cosa si tratta / perché positiva/negativa". Nessun LLM per il box deterministico, nessuna migrazione.

## Contesto (infra esistente)
- `SentimentOverTime({data, extremes, projectId, filters})`: AreaChart impilato + 2 card ▲/▼ (settimana più positiva/negativa). Ogni card mostra `Tema: {extremes.{polarity}.theme}` + `<PeakSays polarity=…>` (bottone LLM "Cosa si dice"). Gli extremes vengono da `analytics_summary.sentiment_extremes` = `{positive:{week_start,count,theme}, negative:{…}}`.
- `_sentiment_extremes(db, conds, sot, taxonomy, name_by_id)` in `sql_summary.py`: `block(w, key)` calcola `theme` via `_top_theme(_peak_week_rows(...settimana...), …)` sulle righe **di tutta** la settimana (non filtrate per polarità).
- **Ondata 1 (branch base, riusabile):** pura `interaction_peak(rows, taxonomy, name_by_id)` in `themes.py` (top_post ranked by `interactions(r)` + tema dominante `assign_themes` + sottotema keyword word-boundary + `total/likes/comments/shares`); `_interaction_peak_rows(db, conds, week_start, week_end)` in `sql_summary.py` (fetch ricco: `text, sentiment, published_at, likes, comments, shares, author_handle, url, engagement`, strip tz, no limit); endpoint `GET /analytics/interaction-peak`. Frontend `InteractionsOverTime` con box + link al top post; tipo `InteractionTopPost {author_handle, text, url:string|null, interactions, share_pct}`.
- `interactions(row)` ibrido in `aggregate.py` (likes+comments+shares se ≥1 non-None, else `engagement`); `_num` coercizione. `assign_themes`/`word_cloud` in `themes.py`/`insights.py`.
- Soglie polarità (come `peak_context`): positive = `sentiment > 0.33`, negative = `sentiment < -0.33`; NULL escluso.

## Decisioni (brainstorming)
1. **Scope ondata:** solo SENTIMENT (indici = ondata successiva). Base branch = `interaction-peak` per riuso DRY; i due branch "Picchi spiegati" atterrano insieme.
2. **Box completo** come interazioni: sottotema + **post rappresentativo con link** (il più interagito tra le mention di quella polarità nella settimana estrema) + tema. Deterministico, no LLM. Il PeakSays LLM resta invariato.
3. **DRY:** estrarre da `interaction_peak` una pura condivisa `peak_detail` riusata sia da interaction_peak sia dal contesto sentiment; estrarre un componente presentazionale `PeakTopPost` riusato dai due pannelli.
4. **Basi coerenti:** tema/sottotema/top-post del box sentiment calcolati sulle righe **di quella polarità** (coerente con "perché positiva/negativa" e col focus polarità del PeakSays), potenzialmente diversi dal `theme` all-week degli extremes (che resta come fallback pre-load).

---

## Componenti

### 1. Backend — refactor DRY `peak_detail` (`app/metrics/themes.py`)
Estrarre la selezione top-post + tema + sottotema (oggi inline in `interaction_peak`) in una pura riusabile:
```python
def peak_detail(rows: list[dict], taxonomy, name_by_id) -> dict:
    """top_post (ranked by interactions) + tema dominante + sottotema keyword.
    Ritorna {"top_post": {...}|None, "theme": str|None, "subtheme": str|None}."""
    if not rows:
        return {"top_post": None, "theme": None, "subtheme": None}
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
            trows = by_theme[best]; best_cnt = 0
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
    return {"top_post": top_post, "theme": theme, "subtheme": subtheme}
```
`interaction_peak` diventa: `d = peak_detail(rows, …)` + i suoi `total/likes/comments/shares` → **return shape INVARIATA** (`{total, likes, comments, shares, top_post, theme, subtheme}`), i test interaction-peak restano verdi (refactor a comportamento preservato). Il ramo `if not rows` di interaction_peak resta (ritorna la sua shape a zero con `top_post/theme/subtheme` = quelli di `peak_detail` vuoto).

### 2. Backend — `sentiment_peak_context` (`app/metrics/sql_summary.py`)
```python
def sentiment_peak_context(db, project_id, week_start, polarity,
                           frm, to, channel, exclude_spam=True, exclude_duplicates=True) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)
    rows = _interaction_peak_rows(db, conds, week_start, _week_end(week_start))
    if polarity == "positive":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]
    elif polarity == "negative":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    return peak_detail(rows, taxonomy, name_by_id)
```
Import `peak_detail` da `app.metrics.themes` (accanto a `interaction_peak`). Filtro polarità in **Python post-fetch** (byte-identico sul path puro; nessun GROUP BY nuovo). Riusa `_interaction_peak_rows` (già smoked su Postgres).

### 3. Backend — endpoint (`app/api/analytics.py`)
`GET /projects/{id}/analytics/sentiment-peak?week_start=&polarity=&from=&to=&channel=&exclude_spam=&exclude_duplicates=`:
- `_require_project` (404 cross-org);
- `week_start` non-ISO → 422 (come peak-summary/interaction-peak);
- `polarity` **obbligatoria** e ∈ {`positive`,`negative`} → altrimenti 422 (a differenza di peak-summary dove è opzionale: qui il box È di una polarità);
- ritorna `{"week_start": week_start, "polarity": polarity, **sentiment_peak_context(...)}`.
Lazy (chiamato dalle card), **nessun LLM**. Import `sentiment_peak_context` da `sql_summary`.

### 4. Frontend — tipo + fetch (`api.ts`)
- `SentimentPeak { week_start: string; polarity: "positive" | "negative"; theme: string | null; subtheme: string | null; top_post: InteractionTopPost | null }` (riusa `InteractionTopPost`).
- `fetchSentimentPeak(projectId, weekStart, polarity, filters) -> Promise<SentimentPeak>`: come `fetchInteractionPeak`/`fetchPeakSummary` (stesso helper querystring `qs(filters)` + separatore `?`/`&` + `apiFetch`), append `week_start` (encodeURIComponent) e `polarity`.

### 5. Frontend — componente presentazionale `PeakTopPost`
Estrarre in `components/dashboard/PeakTopPost.tsx` la riga del top post (oggi inline in `InteractionsOverTime`): props `{ post: InteractionTopPost | null; emptyLabel?: string }`. Rende `Post più interagito: @{author_handle} — «{text…}» · {interactions} interazioni ({share_pct}% del totale)` con link **"apri"** (`href={post.url}`, `target="_blank"`, `rel="noopener noreferrer"`) solo se `post.url`; se `post===null` rende `emptyLabel` (default "Nessun post interagito nel picco"). `InteractionsOverTime` viene aggiornato per usare `PeakTopPost` (comportamento e markup identici → nessuna regressione visiva; niente component-test, verifica via build + smoke live).

### 6. Frontend — arricchimento card (`SentimentOverTime.tsx`)
Per ciascuna card ▲/▼: stato `peak: SentimentPeak | null` + `useEffect` che chiama `fetchSentimentPeak(projectId, extremes.{polarity}.week_start, polarity, filters)` (alive-guard, deps `[projectId, weekStart, polarity, JSON.stringify(filters)]`, errore → `setPeak(null)`, box deterministico nascosto ma resta il Tema statico + PeakSays). Quando `peak` è caricato:
- riga Tema · Sottotema **polarity-scoped** dall'endpoint (`peak.theme` · `peak.subtheme`), che sostituisce la riga "Tema:" statica degli extremes; se `peak.subtheme` è null omette "· Sottotema:"; se `peak.theme` è null si ricade sul tema statico.
- `<PeakTopPost post={peak.top_post} />`.
Il PeakSays LLM resta sotto, invariato. Se non ci sono extremes, niente card (come oggi).
Estrarre l'auto-load in un piccolo componente interno o helper per non duplicare la logica tra le 2 card (una funzione componente `SentimentPeakCard` che riceve `polarity` + `extreme` + `projectId` + `filters`).

## Data flow
Le 2 card montano → `fetchSentimentPeak(week, polarity, filters)` → endpoint → `_interaction_peak_rows` (settimana) + filtro polarità (Python) + `peak_detail` → box deterministico (sottotema + post rappresentativo con link + tema polarity-scoped). Nessun LLM; una query leggera per card. PeakSays resta lazy dietro il suo bottone.

## Error handling / edge cases
- Nessuna riga della polarità nella settimana (es. settimana positiva senza mention <-0.33) → `peak_detail` ritorna `{top_post:None, theme:None, subtheme:None}` → `PeakTopPost` mostra "Nessun post interagito nel picco"; la riga Tema ricade sul tema statico degli extremes.
- `total==0` tra le righe polarità → `share_pct=0.0`, top_post = comunque il primo (interactions 0).
- `url` assente sul top post → autore/testo senza link (gestito da `PeakTopPost`).
- No taxonomy → `theme` da word_cloud sulle righe polarità, `subtheme=None`.
- `polarity` assente o diversa da positive/negative → 422 prima di DB/LLM.
- `extremes` null (dataset senza settimane) → nessuna card (invariato).

## Testing
- **Backend puro** (`tests/`): `peak_detail` diretto — rows miste con un top post chiaro + taxonomy → asserisce top_post (autore/testo troncato/url/interactions/share_pct), theme, subtheme (keyword più frequente); rows vuote → shape a None. **Regressione:** i test `test_interaction_peak.py` restano verdi dopo l'estrazione (shape `interaction_peak` invariata).
- **Endpoint sentiment-peak** (via `client`, DB): seed settimana con post positivi e negativi a interazioni diverse → GET `?polarity=negative` → top post del post negativo più interagito + tema/sottotema; `?polarity=positive` → top post positivo; `polarity` mancante o invalida → 422; `week_start` non-ISO → 422; progetto altra org → 404; settimana senza righe della polarità → `top_post=None`.
- **SMOKE POSTGRES OBBLIGATORIO** (filtro polarità + nuovo endpoint sul fetch `_interaction_peak_rows`; driver `postgresql+psycopg://` v3, throwaway :5544): endpoint/pura girano identici su Postgres.
- **Frontend** `api.test.ts`: `fetchSentimentPeak` costruisce l'URL giusto (`/analytics/sentiment-peak?…week_start=…&polarity=negative` + filtri). NIENTE component-test (no jsdom) → `npm run build` + smoke live.
- **Live smoke** (proj 44): le 2 card ▲/▼ mostrano sottotema + post rappresentativo con link + tema polarity-scoped; il PeakSays continua a funzionare.

## Scope
**In:** refactor `peak_detail` (DRY, shape interaction_peak invariata) + `sentiment_peak_context` + endpoint `sentiment-peak` + tipo/fetch frontend + componente `PeakTopPost` (riusato dai 2 pannelli) + arricchimento card in `SentimentOverTime`.
**Fuori:** indici (ondata 3); "cosa si dice" LLM (invariato, resta il PeakSays); conteggi pos/neg extra nel box; grafici/torte; configurazione da UI.

## Open questions
Nessuna (box completo, base branch interaction-peak, top-post = più interagito della polarità, tema/sottotema polarity-scoped, DRY via `peak_detail`+`PeakTopPost` — risolti in brainstorming).

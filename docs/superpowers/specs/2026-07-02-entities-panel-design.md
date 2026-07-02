# Entità & citazioni ricorrenti — pannello (deterministico) — Design

**Data:** 2026-07-02
**Branch:** `entities-panel` (off `main` @ 6d82127)
**Contesto:** 2ª delle 3 ondate "Insight Dashboard" (① momentum ✅; ③ executive summary dopo).

## Goal
Nuovo insight sulla Dashboard: **chi/cosa viene nominato** nella conversazione — hashtag (`#…`) e menzioni (`@…`) ricorrenti — con **volume** e **sentiment**, gli "attori" oltre agli autori. Deterministico, no LLM, nessuna migrazione.

## Contesto (infra esistente da riusare)
- `word_cloud(rows)` in `insights.py` usa già regex `_MENTION_RE = re.compile(r"@\w+")`, `_URL_RE`, `_WORD_RE`, `_EMOJI_RE`, `STOPWORDS`, e `_bucket_sentiment` (da `aggregate`). NB: word_cloud **rimuove** @menzioni e sostituisce `#` con spazio → gli hashtag/menzioni NON compaiono come entità nel word cloud (nessuna sovrapposizione).
- Soglie sentiment (come `channel_breakdown`/`conversation_types`): pos `>0.33`, neg `<-0.33`, neu in mezzo, NULL escluso.
- Endpoint **lazy** `GET /analytics/wordcloud` (`_require_project` + `_fetch_rows` + `return word_cloud(rows)`) = template esatto per `/entities`.
- Frontend: `ChannelList` rende una **barra sentiment impilata** per canale da `{pos,neu,neg}` (stesso shape che userò); `RankedBarList` ha il pattern "Mostra altri (N) ▾/Mostra meno ▴" (top-5 + toggle); `InfoHint "?"` riusabile; pannelli lazy `WordCloud`/`WhatsChanging` (bottone + cache per mount).
- `Dashboard.tsx` monta i pannelli; il word cloud è lazy in fondo.

## Decisioni (brainstorming)
1. **Scope deterministico**: solo hashtag + @menzioni dal `text`. NIENTE domini/URL (già in "Domini"), NIENTE NER/LLM per persone/brand (ondata futura), NIENTE post rappresentativo per entità (opzione "ricca" scartata).
2. **Ricchezza**: volume + **sentiment** per entità (mini-barra impilata). Due sezioni: Hashtag / Menzioni.
3. **Normalizzazione** case-insensitive (lowercase): `#Colazione`==`#colazione`, `@User`==`@user`.
4. **Anti-rumore**: `min_volume` (default 2) poi cap `top_n` (default 25).
5. **Lazy** (bottone), come wordcloud/momentum, per non appesantire il summary.

---

## Componenti

### 1. Backend — pura `entity_breakdown` (`app/metrics/insights.py`)
Nuovo regex accanto agli altri: `_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)` (`_MENTION_RE` già esiste).
```python
def entity_breakdown(rows: list[dict], top_n: int = 25, min_volume: int = 2) -> dict:
    """Hashtag e @menzioni ricorrenti dal testo, con volume (post distinti) e sentiment.
    Normalizzazione lowercase; NULL sentiment escluso dai bucket."""
    def collect(pattern):
        vol: Counter = Counter()
        sent: dict[str, dict] = defaultdict(lambda: {"pos": 0, "neu": 0, "neg": 0})
        for r in rows:
            text = r.get("text") or ""
            found = {m.lower() for m in pattern.findall(text)}   # set → un post conta 1 per entità
            if not found:
                continue
            s = r.get("sentiment")
            bucket = None
            if s is not None:
                bucket = "pos" if s > 0.33 else "neg" if s < -0.33 else "neu"
            for e in found:
                vol[e] += 1
                if bucket:
                    sent[e][bucket] += 1
        ranked = [(e, v) for e, v in vol.most_common() if v >= min_volume][:top_n]
        return [{"entity": e, "volume": v, "sentiment": sent[e]} for e, v in ranked]
    return {"hashtags": collect(_HASHTAG_RE), "mentions": collect(_MENTION_RE)}
```
`Counter`/`defaultdict` già importati in insights.py; `re` già importato.

### 2. Backend — endpoint lazy (`app/api/analytics.py`)
Specchio di `analytics_wordcloud`:
```python
@router.get("/projects/{project_id}/analytics/entities")
def analytics_entities(project_id, frm=Query(None, alias="from"), to=Query(None), channel=Query(None),
                       exclude_spam=Query(True), exclude_duplicates=Query(True),
                       db=Depends(get_db), ctx=Depends(get_current_user)) -> dict:
    _require_project(db, project_id, ctx)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    return entity_breakdown(rows)
```
Import `entity_breakdown` accanto a `word_cloud`. Lazy, **nessun LLM, nessun GROUP BY nuovo** (puro su righe).

### 3. Frontend — tipi + fetch (`api.ts`)
- `EntitySentiment { pos: number; neu: number; neg: number }`
- `EntityItem { entity: string; volume: number; sentiment: EntitySentiment }`
- `Entities { hashtags: EntityItem[]; mentions: EntityItem[] }`
- `fetchEntities(projectId, filters) -> Promise<Entities>` (come `getWordCloud`/`fetchMomentum`: `apiFetch('/projects/{id}/analytics/entities'+qs(filters))`).

### 4. Frontend — componente `EntityList` (riga con barra sentiment)
Modellato su `ChannelList`: per entità = etichetta (con prefisso #/@ già nel valore) + **barra sentiment impilata** (larghezza totale ∝ `volume/maxVolume`, segmenti pos/neu/neg proporzionali ai conteggi) + totale volume a destra. Top-5 + toggle "Mostra altri (N) ▾/Mostra meno ▴" (pattern `RankedBarList`, `useState`). Props: `{ title: string; items: EntityItem[]; hint?: string }`.

### 5. Frontend — pannello lazy `EntityPanel` (`components/dashboard/EntityPanel.tsx`)
Lazy (bottone "Mostra entità ricorrenti", cache per mount, errore→messaggio), come `WhatsChanging`/`WordCloud`. Al load mostra due `EntityList`: **▤ Hashtag** e **@ Menzioni** (grid 2 colonne su sm+). `InfoHint "?"`: "Hashtag e @menzioni citati nei post (case-insensitive), con volume e sentiment". Empty → "Nessuna entità ricorrente". Montato in `Dashboard.tsx` vicino al word cloud.

## Data flow
Apertura pannello → `fetchEntities(projectId, filters)` → endpoint → `_fetch_rows` + `entity_breakdown` (estrazione regex + aggregazione pura) → `{hashtags, mentions}` → due liste con barra sentiment. Nessun LLM; una query, pagata solo all'apertura.

## Error handling / edge cases
- Testo vuoto/None → saltato. Nessuna entità → liste vuote → "Nessuna entità ricorrente".
- Entità sotto `min_volume` (rumore, es. citata 1 volta) → esclusa.
- Sentiment NULL su un post → il post conta nel volume ma non nei bucket (barra somma < volume; la larghezza usa volume, i segmenti i bucket — coerente con ChannelList).
- Post che ripete la stessa entità → conta 1 (set per riga).
- Case: `#Caffè`/`#caffè` collassano (lowercase). `\w` con `re.UNICODE` include lettere accentate.

## Testing
- **Backend puro** (`tests/`): `entity_breakdown` — righe con hashtag/menzioni misti + sentiment noti → asserisce estrazione+normalizzazione lowercase, volume distinct-post (ripetizione conta 1), bucket sentiment pos/neu/neg, filtro `min_volume`, cap `top_n`, separazione hashtags/mentions. Non tautologico (un hashtag con volume/sentiment attesi diverso da una menzione).
- **Endpoint** (`client`, DB): seed post con #/@ e sentiment → GET `/analytics/entities` → `{hashtags, mentions}` popolati coerenti; cross-org → 404.
- **SMOKE POSTGRES** (fetch datetime via `_fetch_rows`; l'estrazione è pura su righe, nessun GROUP BY → basso rischio, ma il fetch va verificato): `postgresql+psycopg://` v3, throwaway :5544.
- **Frontend** `api.test.ts`: `fetchEntities` costruisce l'URL giusto (`/analytics/entities` + filtri). NIENTE component-test (no jsdom) → `npm run build` + smoke live.
- **Live smoke** (proj44): il pannello mostra hashtag e menzioni ricorrenti con barra sentiment.

## Scope
**In:** pura `entity_breakdown` + endpoint lazy `/analytics/entities` + tipi/fetch + `EntityList` + pannello lazy `EntityPanel` + mount Dashboard.
**Fuori:** persone/brand via NER/LLM (ondata futura); domini/URL; post rappresentativo per entità; grafici/torte; configurazione soglie da UI.

## Open questions
Nessuna (deterministico, hashtag+menzioni lowercase, volume+sentiment, due sezioni, lazy — risolti in brainstorming).

# Formato + concentrazione nel box Picco — Design

**Data:** 2026-07-02
**Branch:** `peak-media-format` (off `sentiment-peak` @ 44dd7e0, che impila interaction-peak + sentiment-peak)
**Contesto:** rifinitura del box "Picco" già costruito nelle ondate interaction-peak e sentiment-peak.

## Goal
Sul box del picco (Interazioni-nel-tempo + card sentiment ▲/▼) mostrare **il formato** del post di riferimento (Foto/Video/Carosello/Link/GIF/Misto) e rendere **esplicito** se il picco viene da **un solo post o da più** (oggi è solo implicito nella `share_pct`). Deterministico, no LLM, nessuna migrazione.

## Contesto (infra esistente sul branch base)
- Pura CONDIVISA `peak_detail(rows, taxonomy, name_by_id)` in `app/metrics/themes.py` → `{top_post:{author_handle,text,url,interactions,share_pct}|None, theme, subtheme}`. Usata da `interaction_peak` (che aggiunge total/likes/comments/shares) e da `sentiment_peak_context`.
- `_interaction_peak_rows(db, conds, week_start, week_end)` in `sql_summary.py`: fetch ricco (`text, sentiment, published_at, likes, comments, shares, engagement, author_handle, url`; strip tz; NO limit) riusato da entrambi i context.
- `normalize_media_type(raw: str|None) -> str` in `insights.py` (**già importato** in themes.py): null/vuoto→"(sconosciuto)"; split+strip+upper; ≥2 tipi→"Misto"; 1 tipo→`_MEDIA_LABELS` Foto/Video/Carosello/Link/GIF o `token.title()`.
- `Mention.media_type` = colonna Text (lista per-post comma-joined, es. `PHOTO,PHOTO`=carosello).
- Frontend: componente condiviso `PeakTopPost.tsx` (riga "Post più interagito: @autore — «testo» · N interazioni (X% del totale) [apri]"), usato da `InteractionsOverTime` e dalle card di `SentimentOverTime` (`SentimentPeakCard`). Tipi: `InteractionTopPost {author_handle,text,url,interactions,share_pct}`, `InteractionPeak {…,top_post,theme,subtheme}`, `SentimentPeak {week_start,polarity,theme,subtheme,top_post}`.

## Decisioni (concordate con l'utente)
1. **Formato** del top post: nuova voce `media_type` (etichetta normalizzata) → mostrata come "· Formato: {media_type}".
2. **Concentrazione esplicita**: `n_posts` = numero di post nella finestra del picco (per il box interazioni) / nella polarità (per il box sentiment). Frase: se `n_posts == 1` → "da 1 post soltanto"; altrimenti → "1 di {n_posts} post" (la `share_pct` NON viene ripetuta: resta nella riga interazioni "(X% del totale)"). Vedi §5 per la formulazione finale.
3. Deterministico, no LLM. Vale per **entrambi** i box via i componenti/pure condivisi (`peak_detail`, `PeakTopPost`).

---

## Componenti

### 1. Backend — fetch (`app/metrics/sql_summary.py`)
In `_interaction_peak_rows`: aggiungi `Mention.media_type` alle colonne del `select(...)` e `"media_type": r.media_type` al dict di ogni riga. Nient'altro cambia (strip tz, no limit, conds invariati). Il campo fluisce automaticamente sia a `interaction_peak_context` sia a `sentiment_peak_context` (entrambi passano queste righe a `peak_detail`/`interaction_peak`).

### 2. Backend — pura (`app/metrics/themes.py`)
In `peak_detail`:
- `top_post` guadagna `"media_type": normalize_media_type(top.get("media_type"))` (etichetta sempre valorizzata: "(sconosciuto)" se assente).
- il return guadagna `"n_posts": len(rows)`; nel ramo `if not rows` → `"n_posts": 0` (con `top_post: None`).

Nuova shape `peak_detail`: `{"top_post": {author_handle,text,url,interactions,share_pct,media_type}|None, "theme": …, "subtheme": …, "n_posts": int}`.

In `interaction_peak`: aggiungi `"n_posts": d["n_posts"]` al return (shape estesa additivamente); il ramo `if not rows` ritorna `"n_posts": 0`. La return shape passa da 7 a 8 chiavi (+`n_posts`) e il `top_post` da 5 a 6 chiavi (+`media_type`) → **aggiornare `tests/test_interaction_peak.py`** che asseriscono le chiavi/valori (aggiungere le assert su media_type/n_posts; l'esistente resta valido come regressione dei campi già presenti).

### 3. Backend — endpoint (nessuna modifica)
`interaction_peak_summary` e `sentiment_peak_summary` fanno `**` spread di `interaction_peak(...)` / `sentiment_peak_context(...)` → i nuovi campi (`n_posts`, `top_post.media_type`) compaiono automaticamente. Nessun cambto di firma/route.

### 4. Frontend — tipi (`api.ts`)
- `InteractionTopPost` guadagna `media_type: string`.
- `InteractionPeak` guadagna `n_posts: number`.
- `SentimentPeak` guadagna `n_posts: number`.

### 5. Frontend — componente condiviso (`PeakTopPost.tsx`)
Props estese: `{ post: InteractionTopPost | null; nPosts?: number; emptyLabel?: string }`.
- Quando `post` presente: la riga esistente + "· Formato: {post.media_type}" (subito dopo le interazioni/share); e — se `nPosts` è definito — la **frase concentrazione**: `nPosts === 1` → "da 1 post soltanto"; altrimenti "1 di {nPosts} post · pesa {post.share_pct}% del totale". (La `share_pct` resta anche nel testo interazioni esistente; la frase concentrazione la ripete a parole → accettato per chiarezza, oppure vedi §nota.)
- Quando `post === null`: `emptyLabel` invariato (default "Nessun post interagito nel picco"); niente formato/concentrazione.

**Nota (evitare doppione share_pct):** la riga post esistente termina già con "({share_pct}% del totale)". Per non ripetere due volte la %, la frase concentrazione userà: `nPosts===1` → "· da 1 post soltanto"; altrimenti "· 1 di {nPosts} post" (la % resta nella riga interazioni). Questa è la formulazione finale adottata.

### 6. Frontend — uso nei due box
- `InteractionsOverTime`: `<PeakTopPost post={peak.top_post} nPosts={peak.n_posts} />`.
- `SentimentPeakCard` (in `SentimentOverTime`): `<PeakTopPost post={peak.top_post} nPosts={peak.n_posts} />`.
Nessun'altra modifica di layout; tema/sottotema/PeakSays invariati.

## Data flow
Il fetch della settimana-picco include ora `media_type` → `peak_detail` etichetta il formato del top post e conta `n_posts` → gli endpoint restituiscono i campi in più → `PeakTopPost` mostra formato + concentrazione in entrambi i box. Nessun LLM, nessuna query aggiuntiva.

## Error handling / edge cases
- `media_type` assente/NULL sul top post → `normalize_media_type` → "(sconosciuto)" (mostrato come "Formato: (sconosciuto)").
- `n_posts == 0` (nessun post nella finestra/polarità) → `top_post None` → `PeakTopPost` mostra solo `emptyLabel` (niente formato/concentrazione).
- `n_posts == 1` → "· da 1 post soltanto".
- `media_type` multi-tipo DISTINTO (es. `PHOTO,VIDEO`) → "Misto"; carosello = token letterale `CAROUSEL` → "Carosello". NB: `normalize_media_type` usa `set()` → `PHOTO,PHOTO,PHOTO` collassa a 1 tipo distinto → "Foto" (NON "Carosello").

## Testing
- **Backend puro** (`tests/test_interaction_peak.py` aggiornato + eventuale nuovo caso in `tests/test_sentiment_peak.py`): `peak_detail`/`interaction_peak` ritornano `top_post.media_type` normalizzato e `n_posts=len(rows)`; caso media_type carosello/misto/assente; caso `n_posts` corretto; rows vuote → `n_posts=0, top_post None`.
- **Endpoint**: `interaction-peak` e `sentiment-peak` includono `n_posts` e `top_post.media_type` nel JSON (estendere un test esistente per asserirli).
- **SMOKE POSTGRES OBBLIGATORIO** (select `_interaction_peak_rows` modificato; driver `postgresql+psycopg://` v3, throwaway :5544): `tests/test_sentiment_peak.py tests/test_interaction_peak.py` verdi su Postgres.
- **Frontend** `api.test.ts`: gli URL non cambiano; se serve, un test che il tipo `n_posts`/`media_type` è nel parse (opzionale). NIENTE component-test (no jsdom) → `npm run build` + smoke live.
- **Live smoke** (proj 44): il box Interazioni mostra "Formato: …" e "1 di N post" / "da 1 post soltanto"; idem le card sentiment.

## Scope
**In:** `media_type` nel fetch + in `peak_detail.top_post`; `n_posts` in `peak_detail`/`interaction_peak`; tipi frontend; `PeakTopPost` mostra formato + concentrazione; uso nei due box; test aggiornati + smoke Postgres.
**Fuori:** indici (ondata futura); paginazione/totale della sezione Dati (problema separato già emerso); più metadati del post (reach/engagement sono 0% nei dati reali); grafici.

## Open questions
Nessuna (formato via normalize_media_type, concentrazione = n_posts con frase "1 di N post" / "da 1 post soltanto", % non ripetuta — risolti).

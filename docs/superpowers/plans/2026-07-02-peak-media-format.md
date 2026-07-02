# Formato + concentrazione nel box Picco — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrare nel box "Picco" (interazioni + sentiment) il FORMATO del post di riferimento (Foto/Video/Carosello/Link/GIF/Misto) e rendere esplicito se il picco viene da un solo post o da più (`n_posts`).

**Architecture:** Backend — porta `media_type` nel fetch `_interaction_peak_rows`, aggiungi `media_type` (normalizzato) al `top_post` e `n_posts=len(rows)` alla pura CONDIVISA `peak_detail`; `interaction_peak` propaga `n_posts`; gli endpoint spreadano i risultati → i nuovi campi appaiono in entrambi i box senza cambi di route. Frontend — estendi i tipi, mostra "· Formato: …" + "· 1 di N post"/"· da 1 post soltanto" nel componente condiviso `PeakTopPost`, usato dai due box. Deterministico, no LLM, nessuna migrazione/dip.

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints

- DETERMINISTICO, NO LLM; nessuna migrazione DB; nessuna nuova dipendenza.
- `media_type` etichettato via `normalize_media_type` (GIÀ importato in themes.py da insights: null/vuoto→"(sconosciuto)", ≥2 tipi→"Misto", 1 tipo→Foto/Video/Carosello/Link/GIF o `token.title()`).
- `peak_detail` è CONDIVISA (interaction_peak + sentiment_peak_context) → il formato/`n_posts` appaiono in ENTRAMBI i box automaticamente. Shape estesa additivamente: `top_post` +`media_type`, return +`n_posts`.
- I test `tests/test_interaction_peak.py` asseriscono chiavi singole (non dict-equality) → restano verdi; vanno ESTESI con assert su `n_posts`/`media_type` (non "riparati").
- Frase concentrazione (in `PeakTopPost`): `nPosts===1` → "· da 1 post soltanto"; altrimenti "· 1 di {nPosts} post" (la % NON si ripete: resta in "({share_pct}% del totale)").
- **SMOKE POSTGRES OBBLIGATORIO** (select `_interaction_peak_rows` modificato): driver `postgresql+psycopg://` (psycopg v3, NON psycopg2) su throwaway :5544.
- Trailer commit EXACT: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `backend/app/metrics/sql_summary.py` — **modify**: `_interaction_peak_rows` (select + dict) +`media_type`.
- `backend/app/metrics/themes.py` — **modify**: `peak_detail` (top_post +`media_type`, return +`n_posts`); `interaction_peak` (+`n_posts`).
- `backend/tests/test_interaction_peak.py` — **modify**: estendi assert (media_type + n_posts) + caso media_type.
- `backend/tests/test_sentiment_peak.py` — **modify**: estendi un test endpoint per asserire `n_posts`/`top_post.media_type`.
- `frontend/src/api.ts` — **modify**: `InteractionTopPost.media_type`, `InteractionPeak.n_posts`, `SentimentPeak.n_posts`.
- `frontend/src/components/dashboard/PeakTopPost.tsx` — **modify**: prop `nPosts?` + righe Formato/concentrazione.
- `frontend/src/components/dashboard/InteractionsOverTime.tsx` — **modify**: passa `nPosts={peak.n_posts}`.
- `frontend/src/components/dashboard/SentimentOverTime.tsx` — **modify**: `SentimentPeakCard` passa `nPosts={peak.n_posts}`.

---

### Task 1: Backend — `media_type` nel fetch + `media_type`/`n_posts` in `peak_detail`

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (`_interaction_peak_rows`)
- Modify: `backend/app/metrics/themes.py` (`peak_detail`, `interaction_peak`)
- Test: `backend/tests/test_interaction_peak.py`, `backend/tests/test_sentiment_peak.py`

**Interfaces:**
- Consumes: `normalize_media_type` (già importato in themes.py), `Mention.media_type` (colonna Text), `interactions`/`assign_themes`/`word_cloud` (già in themes.py).
- Produces: `peak_detail(...) -> {top_post:{author_handle,text,url,interactions,share_pct,media_type}|None, theme, subtheme, n_posts:int}`; `interaction_peak(...)` return +`n_posts`; endpoint `interaction-peak`/`sentiment-peak` JSON +`n_posts` e `top_post.media_type`.

- [ ] **Step 1: Write the failing pure tests (extend test_interaction_peak.py)**

In `backend/tests/test_interaction_peak.py`, estendi il test pura non-vuoto (la parte che chiama `interaction_peak(rows, tax, ...)` e legge `tp = r["top_post"]`) aggiungendo le assert sui nuovi campi, e aggiungi un test dedicato al formato. Esempio (adatta ai nomi/rows reali già nel file — le `rows` devono avere `media_type`):

```python
def test_interaction_peak_media_type_and_nposts():
    rows = [
        {"text": "foto colazione", "author_handle": "@a", "url": "http://x/1",
         "likes": 30, "comments": 10, "shares": 0, "engagement": None,
         "media_type": "PHOTO,PHOTO,PHOTO", "sentiment": 0.5},
        {"text": "un video", "author_handle": "@b", "url": None,
         "likes": 1, "comments": 0, "shares": 0, "engagement": None,
         "media_type": "VIDEO", "sentiment": 0.1},
    ]
    r = interaction_peak(rows, None, {})
    assert r["n_posts"] == 2
    assert r["top_post"]["media_type"] == "Carosello"   # PHOTO,PHOTO,PHOTO → Carosello


def test_interaction_peak_media_type_missing_and_empty_nposts():
    r = interaction_peak([], None, {})
    assert r["n_posts"] == 0 and r["top_post"] is None
    r2 = interaction_peak(
        [{"text": "x", "author_handle": "@a", "url": None, "likes": 1, "comments": 0,
          "shares": 0, "engagement": None, "media_type": None, "sentiment": 0.0}], None, {})
    assert r2["top_post"]["media_type"] == "(sconosciuto)" and r2["n_posts"] == 1
```

Inoltre estendi il test empty esistente (`assert r["total"] == 0 and r["top_post"] is None ...`) aggiungendo `and r["n_posts"] == 0`.

- [ ] **Step 2: Run to verify the new tests fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interaction_peak.py -q`
Expected: FAIL con `KeyError: 'n_posts'` / `KeyError: 'media_type'`.

- [ ] **Step 3: Add `media_type` to the fetch**

In `backend/app/metrics/sql_summary.py`, in `_interaction_peak_rows`: aggiungi `Mention.media_type` al `select(...)` (in fondo alla lista colonne) e `"media_type": r.media_type` al dict di riga. Nuovo select + dict:

```python
    stmt = (
        select(Mention.text, Mention.sentiment, Mention.published_at, Mention.likes,
               Mention.comments, Mention.shares, Mention.engagement, Mention.author_handle,
               Mention.url, Mention.media_type)
        .where(*conds, Mention.published_at >= frm, Mention.published_at <= to)
    )
    result = []
    for r in db.execute(stmt).all():
        dt = r.published_at
        if dt is not None and dt.tzinfo is not None:
            dt = dt.replace(tzinfo=None)
        result.append({"text": r.text, "sentiment": r.sentiment,
                       "published_at": dt.isoformat() if dt is not None else None,
                       "likes": r.likes, "comments": r.comments, "shares": r.shares,
                       "engagement": r.engagement, "author_handle": r.author_handle,
                       "url": r.url, "media_type": r.media_type})
    return result
```

- [ ] **Step 4: Add `media_type` + `n_posts` to `peak_detail` and propagate in `interaction_peak`**

In `backend/app/metrics/themes.py`, `peak_detail`:
- nel dict `top_post`, dopo `"share_pct": …,` aggiungi la riga: `"media_type": normalize_media_type(top.get("media_type")),`
- il ramo `if not rows:` diventa: `return {"top_post": None, "theme": None, "subtheme": None, "n_posts": 0}`
- il return finale diventa: `return {"top_post": top_post, "theme": theme, "subtheme": subtheme, "n_posts": len(rows)}`

In `interaction_peak`:
- il ramo `if not rows:` aggiunge `"n_posts": 0` al dict ritornato (accanto a `"subtheme": None`).
- il return finale aggiunge `"n_posts": d["n_posts"]` (accanto a `"subtheme": d["subtheme"]`).

- [ ] **Step 5: Run pure tests + interaction-peak regression**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interaction_peak.py -q`
Expected: PASS (nuovi test + quelli preesistenti invariati).

- [ ] **Step 6: Extend a sentiment endpoint test for the new fields**

In `backend/tests/test_sentiment_peak.py`, nel test endpoint negativo esistente (quello che asserisce `body["top_post"]["author_handle"] == "ang"`), aggiungi:

```python
    assert body["n_posts"] >= 1
    assert "media_type" in body["top_post"]
```

(Se il fixture di seed non imposta `media_type`, va bene: `normalize_media_type(None)` → "(sconosciuto)", quindi `body["top_post"]["media_type"]` esiste comunque.)

- [ ] **Step 7: Run full backend suite (SQLite)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS (tutta la suite; interaction-peak + sentiment-peak inclusi).

- [ ] **Step 8: MANDATORY Postgres smoke**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
sleep 4
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_sentiment_peak.py tests/test_interaction_peak.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (nuova colonna `media_type` nel select). Se emerge una discrepanza, correggi e rilancia SQLite + Postgres.

- [ ] **Step 9: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/app/metrics/themes.py backend/tests/test_interaction_peak.py backend/tests/test_sentiment_peak.py
git commit -m "$(printf 'feat(analytics): formato (media_type) + n_posts nel box picco (peak_detail condivisa)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — tipi + `PeakTopPost` (formato + concentrazione) nei due box

**Files:**
- Modify: `frontend/src/api.ts` (`InteractionTopPost`, `InteractionPeak`, `SentimentPeak`)
- Modify: `frontend/src/components/dashboard/PeakTopPost.tsx`
- Modify: `frontend/src/components/dashboard/InteractionsOverTime.tsx`
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`

**Interfaces:**
- Consumes: endpoint fields `top_post.media_type: string` + `n_posts: number` (Task 1).
- Produces: `PeakTopPost` con prop `nPosts?: number`.

- [ ] **Step 1: Extend the types in `api.ts`**

- `InteractionTopPost` → aggiungi `media_type: string`:
```ts
export interface InteractionTopPost { author_handle: string; text: string; url: string | null; interactions: number; share_pct: number; media_type: string }
```
- `InteractionPeak` → aggiungi `n_posts: number` (accanto a `subtheme`):
```ts
export interface InteractionPeak {
  week_start: string; total: number; likes: number; comments: number; shares: number;
  top_post: InteractionTopPost | null; theme: string | null; subtheme: string | null; n_posts: number;
}
```
- `SentimentPeak` → aggiungi `n_posts: number`:
```ts
export interface SentimentPeak {
  week_start: string; polarity: "positive" | "negative";
  theme: string | null; subtheme: string | null; top_post: InteractionTopPost | null; n_posts: number;
}
```

- [ ] **Step 2: Update `PeakTopPost.tsx` (formato + concentrazione)**

Sostituisci il contenuto di `frontend/src/components/dashboard/PeakTopPost.tsx` con:

```tsx
import { InteractionTopPost } from "@/api";

export function PeakTopPost({ post, nPosts, emptyLabel = "Nessun post interagito nel picco" }: {
  post: InteractionTopPost | null; nPosts?: number; emptyLabel?: string;
}) {
  if (!post) {
    return <div className="mt-1 text-sm text-muted-foreground">{emptyLabel}</div>;
  }
  return (
    <div className="mt-1">
      Post più interagito: <span className="font-medium">{post.author_handle}</span> — «{post.text}» · {post.interactions.toLocaleString("it-IT")} interazioni ({post.share_pct}% del totale)
      {post.media_type && <> · Formato: <span className="font-medium">{post.media_type}</span></>}
      {nPosts !== undefined && (nPosts === 1
        ? <> · da 1 post soltanto</>
        : <> · 1 di {nPosts.toLocaleString("it-IT")} post</>)}
      {post.url && (
        <> · <a href={post.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
      )}
    </div>
  );
}
```

- [ ] **Step 3: Pass `nPosts` in `InteractionsOverTime.tsx`**

Trova `<PeakTopPost post={peak.top_post} />` e sostituiscilo con:
```tsx
                <PeakTopPost post={peak.top_post} nPosts={peak.n_posts} />
```

- [ ] **Step 4: Pass `nPosts` in `SentimentOverTime.tsx` (SentimentPeakCard)**

Nel `SentimentPeakCard`, trova `<PeakTopPost post={peak.top_post} />` (renderizzato quando `peak` è caricato) e sostituiscilo con:
```tsx
      {peak && <div className="text-xs"><PeakTopPost post={peak.top_post} nPosts={peak.n_posts} /></div>}
```
(mantieni il wrapper `text-xs` esistente attorno a `PeakTopPost`; se nel file la struttura è leggermente diversa, aggiungi solo `nPosts={peak.n_posts}` alla prop esistente.)

- [ ] **Step 5: Run vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (i test esistenti passano; gli URL non cambiano) + build tsc pulito (i nuovi campi tipizzati correttamente).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/dashboard/PeakTopPost.tsx frontend/src/components/dashboard/InteractionsOverTime.tsx frontend/src/components/dashboard/SentimentOverTime.tsx
git commit -m "$(printf 'feat(dashboard): formato del post + "1 di N post" nel box picco (PeakTopPost)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (controller)

**Spec coverage:** §1 fetch media_type → Task 1 Step 3 ✓; §2 peak_detail media_type+n_posts + interaction_peak propagazione → Step 4 ✓; §3 endpoint invariati (spread) → nessuno step necessario (verificato via test endpoint Step 6) ✓; §4 tipi frontend → Task 2 Step 1 ✓; §5 PeakTopPost formato+concentrazione (no doppione %) → Step 2 ✓; §6 uso nei due box → Step 3-4 ✓; testing (pura+endpoint+Postgres) → Task 1 Step 1/6/8 ✓; edge cases (media_type None→"(sconosciuto)", n_posts 0/1, misto/carosello) coperti dai test/normalize ✓.

**Placeholder scan:** nessun TODO/TBD. I test estendono file reali con rows che includono `media_type`; l'implementer adatta ai nomi già presenti.

**Type consistency:** `media_type: string` (backend sempre valorizzato via normalize → mai null → tipo TS `string` non `string|null`), `n_posts: number` in InteractionPeak + SentimentPeak, `nPosts?: number` in PeakTopPost. `peak_detail` shape estesa coerente tra themes.py, interaction_peak (propaga n_posts), endpoint (spread) e tipi TS.

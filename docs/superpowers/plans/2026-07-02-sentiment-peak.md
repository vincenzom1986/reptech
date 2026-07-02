# Sentiment-picco spiegato (box completo, DRY) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Portare le 2 card ▲/▼ di "Sentiment nel tempo" allo stesso livello del box interazioni-picco: sottotema + post rappresentativo con link (deterministico, no LLM), riusando la logica del picco via una pura condivisa `peak_detail` e un componente `PeakTopPost`.

**Architecture:** Backend — estrarre da `interaction_peak` una pura `peak_detail(rows,taxonomy,name_by_id)` (top_post+tema+sottotema), riusata da un nuovo `sentiment_peak_context` che fetcha la settimana estrema (fetch ricco già esistente `_interaction_peak_rows`), filtra per polarità in Python e chiama `peak_detail`; endpoint lazy `GET /analytics/sentiment-peak?week_start=&polarity=`. Frontend — estrarre `PeakTopPost` dal box interazioni (riuso nei due pannelli) e arricchire le card sentiment con auto-load del nuovo endpoint. `interaction_peak` mantiene shape invariata (refactor comportamento-preservato); nessuna migrazione/dipendenza; PeakSays LLM invariato.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints

- DETERMINISTICO, NO LLM per il box (il PeakSays LLM esistente resta invariato); nessuna migrazione DB; nessuna nuova dipendenza.
- `peak_detail` va in **`app/metrics/themes.py`** (usa `assign_themes`/`word_cloud`/`interactions` già importati lì; in insights.py creerebbe un ciclo). `interaction_peak` deve chiamare `peak_detail` e **mantenere la return shape identica** `{total, likes, comments, shares, top_post, theme, subtheme}` → `tests/test_interaction_peak.py` DEVE restare verde (refactor comportamento-preservato).
- Shape `peak_detail`: `{"top_post": {author_handle, text[:140], url, interactions, share_pct}|None, "theme": str|None, "subtheme": str|None}`. `share_pct = round(top_int/total*100, 1)` con `0.0` se `total==0`. `author_handle` fallback `"(sconosciuto)"`. `text` troncato a 140. subtheme = keyword del tema dominante con più match word-boundary (`None` senza taxonomy). theme = tema dominante `assign_themes`, fallback top term `word_cloud`.
- Soglie polarità (identiche a `peak_context`): positive = `sentiment is not None and sentiment > 0.33`; negative = `sentiment is not None and sentiment < -0.33`. Filtro in **Python post-fetch** (nessun GROUP BY nuovo).
- `sentiment_peak_context` riusa `_interaction_peak_rows` (fetch ricco già smoked, **no limit**, strip tz su `published_at`).
- Endpoint `GET /projects/{id}/analytics/sentiment-peak?week_start=&polarity=&from=&to=&channel=&exclude_spam=&exclude_duplicates=`: `_require_project` → 404 cross-org; `week_start` non-ISO → 422; `polarity` **obbligatoria** e ∈ {`positive`,`negative`} → 422; return `{"week_start": week_start, "polarity": polarity, **sentiment_peak_context(...)}`. LAZY, no LLM.
- **SMOKE POSTGRES OBBLIGATORIO** (filtro polarità + endpoint sul fetch `_interaction_peak_rows`): driver `postgresql+psycopg://` (psycopg **v3**, NON psycopg2) su throwaway :5544.
- Frontend: NIENTE component-test (no jsdom) → solo `api.test.ts` (mock `globalThis.fetch` via `vi.spyOn`) + `npm run build`. `PeakTopPost` deve riprodurre **esattamente** il markup inline attuale di `InteractionsOverTime` (nessuna regressione visiva).
- Trailer commit EXACT: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `backend/app/metrics/themes.py` — **modify**: estrai `peak_detail`; `interaction_peak` la richiama (shape invariata).
- `backend/app/metrics/sql_summary.py` — **modify**: importa `peak_detail`; aggiungi `sentiment_peak_context`.
- `backend/app/api/analytics.py` — **modify**: importa `sentiment_peak_context`; aggiungi endpoint `sentiment-peak`.
- `backend/tests/test_sentiment_peak.py` — **create**: pura `peak_detail` + endpoint.
- `frontend/src/api.ts` — **modify**: tipo `SentimentPeak` + `fetchSentimentPeak`.
- `frontend/src/components/dashboard/PeakTopPost.tsx` — **create**: riga top-post riusabile.
- `frontend/src/components/dashboard/InteractionsOverTime.tsx` — **modify**: usa `<PeakTopPost>` al posto del markup inline.
- `frontend/src/components/dashboard/SentimentOverTime.tsx` — **modify**: `SentimentPeakCard` interno con auto-load + `PeakTopPost`.
- `frontend/src/api.test.ts` — **modify**: test `fetchSentimentPeak`.

---

### Task 1: Backend — `peak_detail` (DRY) + `sentiment_peak_context` + endpoint

**Files:**
- Modify: `backend/app/metrics/themes.py` (funzione `interaction_peak`)
- Modify: `backend/app/metrics/sql_summary.py` (import riga 12 + nuova `sentiment_peak_context` dopo `interaction_peak_context`)
- Modify: `backend/app/api/analytics.py` (import riga 12 + nuovo endpoint dopo `interaction_peak_summary`)
- Test: `backend/tests/test_sentiment_peak.py` (create)

**Interfaces:**
- Consumes: `interactions`, `assign_themes`, `word_cloud`, `_num` (già in themes.py); `_interaction_peak_rows`, `_summary_where`, `_week_end`, `_load_taxonomy` (già in sql_summary.py); `_require_project` (analytics.py).
- Produces:
  - `peak_detail(rows: list[dict], taxonomy, name_by_id) -> dict` → `{"top_post": {"author_handle","text","url","interactions","share_pct"}|None, "theme": str|None, "subtheme": str|None}` (in themes.py)
  - `sentiment_peak_context(db, project_id, week_start, polarity, frm, to, channel, exclude_spam=True, exclude_duplicates=True) -> dict` → `{top_post, theme, subtheme}` (in sql_summary.py)
  - endpoint `GET /projects/{project_id}/analytics/sentiment-peak` → `{"week_start", "polarity", "top_post", "theme", "subtheme"}`

- [ ] **Step 1: Write the failing test for `peak_detail` (pure)**

Crea `backend/tests/test_sentiment_peak.py` con l'import in cima al file e questo primo test. (Riusa lo stile di `tests/test_interaction_peak.py`.)

```python
from datetime import datetime, timedelta, timezone

from app.metrics.themes import peak_detail


def _tax():
    return [{"id": "t1", "name": "Prezzo", "keywords": ["caro", "costoso"]},
            {"id": "t2", "name": "Qualità", "keywords": ["buono"]}]


def test_peak_detail_picks_top_and_subtheme():
    rows = [
        {"text": "troppo caro davvero caro", "author_handle": "a1", "url": "http://x/1",
         "likes": 10, "comments": 5, "shares": 0, "engagement": None, "sentiment": -0.9},
        {"text": "caro ma buono", "author_handle": "a2", "url": None,
         "likes": 1, "comments": 0, "shares": 0, "engagement": None, "sentiment": -0.5},
    ]
    d = peak_detail(rows, _tax(), {"t1": "Prezzo", "t2": "Qualità"})
    assert d["top_post"]["author_handle"] == "a1"
    assert d["top_post"]["url"] == "http://x/1"
    assert d["top_post"]["interactions"] == 15          # 10+5+0
    assert 0 < d["top_post"]["share_pct"] < 100          # 15 / (15+1) → ~93.8
    assert d["theme"] == "Prezzo"                        # 2 righe t1 vs 1 t2
    assert d["subtheme"] == "caro"                       # keyword più frequente


def test_peak_detail_empty_rows():
    assert peak_detail([], _tax(), {}) == {"top_post": None, "theme": None, "subtheme": None}
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sentiment_peak.py -q`
Expected: FAIL con `ImportError: cannot import name 'peak_detail'`.

- [ ] **Step 3: Extract `peak_detail` in `themes.py` and refactor `interaction_peak`**

In `backend/app/metrics/themes.py`, sostituisci l'intera funzione `interaction_peak` (attuale, dal `def interaction_peak` fino al `return {...}` finale) con `peak_detail` + `interaction_peak` che la richiama. Nuovo codice:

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
    theme = None
    subtheme = None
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
                    best_cnt = c
                    subtheme = kw
    if theme is None:
        wc = word_cloud(rows, top_n=1)
        theme = wc[0]["term"] if wc else None
    return {"top_post": top_post, "theme": theme, "subtheme": subtheme}


def interaction_peak(rows: list[dict], taxonomy, name_by_id) -> dict:
    if not rows:
        return {"total": 0, "likes": 0, "comments": 0, "shares": 0, "top_post": None, "theme": None, "subtheme": None}
    likes = round(sum(_num(r.get("likes")) for r in rows))
    comments = round(sum(_num(r.get("comments")) for r in rows))
    shares = round(sum(_num(r.get("shares")) for r in rows))
    total = round(sum(interactions(r) for r in rows))
    d = peak_detail(rows, taxonomy, name_by_id)
    return {"total": total, "likes": likes, "comments": comments, "shares": shares,
            "top_post": d["top_post"], "theme": d["theme"], "subtheme": d["subtheme"]}
```

- [ ] **Step 4: Run the pure tests + interaction-peak regression**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sentiment_peak.py tests/test_interaction_peak.py -q`
Expected: PASS (i 2 nuovi + tutti i test interaction-peak invariati).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/themes.py backend/tests/test_sentiment_peak.py
git commit -m "$(printf 'refactor(themes): estrai peak_detail condivisa da interaction_peak\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

- [ ] **Step 6: Add `sentiment_peak_context` in `sql_summary.py`**

In `backend/app/metrics/sql_summary.py`: (1) estendi l'import a riga 12 da
`from app.metrics.themes import assign_themes, interaction_peak`
a
`from app.metrics.themes import assign_themes, interaction_peak, peak_detail`.
(2) Aggiungi questa funzione subito dopo `interaction_peak_context` (che termina con `return interaction_peak(rows, taxonomy, name_by_id)`):

```python
def sentiment_peak_context(db: Session, project_id: int, week_start: str, polarity: str,
                           frm: str | None, to: str | None, channel: str | None,
                           exclude_spam: bool = True, exclude_duplicates: bool = True) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)
    rows = _interaction_peak_rows(db, conds, week_start, _week_end(week_start))
    if polarity == "positive":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]
    elif polarity == "negative":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    return peak_detail(rows, taxonomy, name_by_id)
```

- [ ] **Step 7: Write the failing endpoint tests**

Aggiungi a `backend/tests/test_sentiment_peak.py` i test dell'endpoint. Usa il fixture `client` e i fixtures di seed come `tests/test_interaction_peak.py` (leggi quel file per i nomi esatti dei fixture di progetto/seed e per come si costruiscono le mention con `published_at`, `sentiment`, `likes/comments/shares`, `author_handle`, `url`). Struttura attesa (adatta i nomi ai fixture reali del file interaction-peak):

```python
def test_sentiment_peak_endpoint_negative(client, seeded_project_week):
    # seeded_project_week: settimana con post positivi e negativi a interazioni diverse;
    # il post negativo più interagito è @ang con 40 interazioni e url noto.
    pid, week = seeded_project_week
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": week, "polarity": "negative"})
    assert r.status_code == 200
    body = r.json()
    assert body["week_start"] == week
    assert body["polarity"] == "negative"
    assert body["top_post"]["author_handle"] == "ang"
    assert body["top_post"]["interactions"] == 40
    assert body["theme"] is not None  # taxonomy presente


def test_sentiment_peak_endpoint_positive_differs(client, seeded_project_week):
    pid, week = seeded_project_week
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": week, "polarity": "positive"})
    assert r.status_code == 200
    assert r.json()["top_post"]["author_handle"] == "bea"  # top post POSITIVO, diverso da 'ang'


def test_sentiment_peak_bad_polarity_422(client, seeded_project_week):
    pid, week = seeded_project_week
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": week, "polarity": "boh"})
    assert r.status_code == 422


def test_sentiment_peak_missing_polarity_422(client, seeded_project_week):
    pid, week = seeded_project_week
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak", params={"week_start": week})
    assert r.status_code == 422


def test_sentiment_peak_bad_week_422(client, seeded_project_week):
    pid, _ = seeded_project_week
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": "nope", "polarity": "negative"})
    assert r.status_code == 422


def test_sentiment_peak_cross_org_404(raw_client_other_org, seeded_project_week):
    # progetto di un'altra org → 404 (usa lo stesso pattern di test_interaction_peak.py cross-org)
    pid, week = seeded_project_week
    r = raw_client_other_org.get(f"/projects/{pid}/analytics/sentiment-peak",
                                 params={"week_start": week, "polarity": "negative"})
    assert r.status_code == 404


def test_sentiment_peak_empty_polarity_no_top(client, seeded_project_positive_only):
    # settimana con SOLO post positivi → polarity=negative → nessuna riga → top_post None
    pid, week = seeded_project_positive_only
    r = client.get(f"/projects/{pid}/analytics/sentiment-peak",
                   params={"week_start": week, "polarity": "negative"})
    assert r.status_code == 200
    assert r.json()["top_post"] is None
```

**Nota per l'implementer:** apri `tests/test_interaction_peak.py` e riusa i suoi fixture di seed (rinominando/estendendoli se serve un mix positivo/negativo e un caso solo-positivo). Se un fixture come `seeded_project_positive_only` non esiste, crealo aggiungendo mention con `sentiment > 0.33` soltanto. I test devono essere NON tautologici: il top post negativo (@ang, 40) deve essere diverso dal top positivo (@bea) e più interagito dei negativi minori.

- [ ] **Step 8: Run to verify endpoint tests fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_sentiment_peak.py -q`
Expected: FAIL con 404/route non trovata (endpoint non ancora aggiunto).

- [ ] **Step 9: Add the endpoint in `analytics.py`**

In `backend/app/api/analytics.py`: (1) estendi l'import a riga 12 da
`from app.metrics.sql_summary import sql_summary, peak_context, interaction_peak_context, _load_taxonomy`
a
`from app.metrics.sql_summary import sql_summary, peak_context, interaction_peak_context, sentiment_peak_context, _load_taxonomy`.
(2) Aggiungi l'endpoint subito dopo `interaction_peak_summary` (che termina con `**interaction_peak_context(...)}`):

```python
@router.get("/projects/{project_id}/analytics/sentiment-peak")
def sentiment_peak_summary(
    project_id: int,
    week_start: str = Query(...),
    polarity: str = Query(...),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    try:
        date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    if polarity not in ("positive", "negative"):
        raise HTTPException(status_code=422, detail="polarity deve essere 'positive' o 'negative'")
    return {"week_start": week_start, "polarity": polarity,
            **sentiment_peak_context(db, project_id, week_start, polarity, frm, to, channel,
                                     exclude_spam, exclude_duplicates)}
```

- [ ] **Step 10: Run the full backend suite (SQLite)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS (nuovi test sentiment-peak + interaction-peak invariati + resto della suite).

- [ ] **Step 11: MANDATORY Postgres smoke**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
sleep 4
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_sentiment_peak.py tests/test_interaction_peak.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (filtro polarità + fetch datetime identici). Se emerge una discrepanza tz/datetime, allinea in `_interaction_peak_rows` (strip tz già presente) e rilancia SQLite + Postgres.

- [ ] **Step 12: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_sentiment_peak.py
git commit -m "$(printf 'feat(analytics): endpoint sentiment-peak deterministico (sottotema + top post per polarità)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — `PeakTopPost` condiviso + card sentiment arricchite

**Files:**
- Modify: `frontend/src/api.ts` (dopo `fetchInteractionPeak`, righe ~255-267)
- Create: `frontend/src/components/dashboard/PeakTopPost.tsx`
- Modify: `frontend/src/components/dashboard/InteractionsOverTime.tsx` (righe 59-70, blocco top-post inline)
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Consumes: endpoint `GET /analytics/sentiment-peak` → `{week_start, polarity, top_post: {author_handle,text,url,interactions,share_pct}|null, theme, subtheme}`; tipo esistente `InteractionTopPost`; `qs`/`apiFetch` esistenti; `PeakSays` esistente; `SentimentExtremes`/`SentimentWeekPoint` esistenti.
- Produces: tipo `SentimentPeak`, `fetchSentimentPeak(projectId, weekStart, polarity, filters)`, componente `<PeakTopPost post emptyLabel? />`.

- [ ] **Step 1: Write the failing api test for `fetchSentimentPeak`**

In `frontend/src/api.test.ts`, append (mock `globalThis.fetch` come i test esistenti di `fetchInteractionPeak`/`fetchPeakSummary`). Importa `fetchSentimentPeak` da `./api`:

```ts
import { fetchSentimentPeak } from "./api";

test("fetchSentimentPeak builds URL with week_start, polarity and filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-02-02", polarity: "negative", top_post: null, theme: null, subtheme: null }),
      { status: 200 }),
  );
  await fetchSentimentPeak(7, "2026-02-02", "negative", { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/sentiment-peak");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-02-02");
  expect(url).toContain("polarity=negative");
  spy.mockRestore();
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL (`fetchSentimentPeak` non esportata).

- [ ] **Step 3: Add type + fetch in `api.ts`**

Subito dopo `fetchInteractionPeak` (riga ~267), aggiungi:

```ts
export interface SentimentPeak {
  week_start: string; polarity: "positive" | "negative";
  theme: string | null; subtheme: string | null; top_post: InteractionTopPost | null;
}

export async function fetchSentimentPeak(
  projectId: number, weekStart: string, polarity: "positive" | "negative", filters: AnalyticsFilters = {},
): Promise<SentimentPeak> {
  const base = qs(filters);
  const sep = base ? "&" : "?";
  const r = await apiFetch(`/projects/${projectId}/analytics/sentiment-peak${base}${sep}week_start=${encodeURIComponent(weekStart)}&polarity=${polarity}`);
  if (!r.ok) throw new Error(`fetchSentimentPeak failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Run api test to verify it passes**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Create `PeakTopPost.tsx` reproducing the current inline markup**

Crea `frontend/src/components/dashboard/PeakTopPost.tsx`. Deve riprodurre **byte-per-byte** il markup attuale del blocco top-post di `InteractionsOverTime` (righe 59-70: `<div className="mt-1">` quando c'è il post, `<div className="mt-1 text-sm text-muted-foreground">` per l'empty):

```tsx
import { InteractionTopPost } from "@/api";

export function PeakTopPost({ post, emptyLabel = "Nessun post interagito nel picco" }: {
  post: InteractionTopPost | null; emptyLabel?: string;
}) {
  if (!post) {
    return <div className="mt-1 text-sm text-muted-foreground">{emptyLabel}</div>;
  }
  return (
    <div className="mt-1">
      Post più interagito: <span className="font-medium">{post.author_handle}</span> — «{post.text}» · {post.interactions.toLocaleString("it-IT")} interazioni ({post.share_pct}% del totale)
      {post.url && (
        <> · <a href={post.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Use `<PeakTopPost>` in `InteractionsOverTime.tsx`**

In `frontend/src/components/dashboard/InteractionsOverTime.tsx`: aggiungi l'import `import { PeakTopPost } from "./PeakTopPost";` (accanto agli altri import) e sostituisci l'intero blocco ternario righe 59-70 (dal `{peak.top_post ? (` fino al `)}` di chiusura del ternario) con:

```tsx
                <PeakTopPost post={peak.top_post} />
```

Il resto del box (titolo, spaccato Like/Commenti/Condivisioni, riga Tema/Sottotema) resta invariato.

- [ ] **Step 7: Build to verify no regression on InteractionsOverTime**

Run: `cd frontend && npm run build`
Expected: build OK (tsc pulito). Il comportamento del box interazioni è identico (markup preservato in `PeakTopPost`).

- [ ] **Step 8: Enrich `SentimentOverTime.tsx` with `SentimentPeakCard`**

In `frontend/src/components/dashboard/SentimentOverTime.tsx`:
1. Aggiorna gli import: aggiungi `useEffect, useState` da `"react"`; `SentimentPeak, fetchSentimentPeak` da `"@/api"`; `PeakTopPost` da `"./PeakTopPost"`.
2. Definisci una funzione-componente interna `SentimentPeakCard` (prima o dopo `SentimentOverTime`, stesso file) che incapsula l'auto-load e il rendering di UNA card:

```tsx
function SentimentPeakCard({ polarity, weekStart, count, fallbackTheme, projectId, filters }: {
  polarity: "positive" | "negative"; weekStart: string; count: number;
  fallbackTheme: string | null; projectId: number; filters: AnalyticsFilters;
}) {
  const [peak, setPeak] = useState<SentimentPeak | null>(null);
  useEffect(() => {
    let alive = true;
    fetchSentimentPeak(projectId, weekStart, polarity, filters)
      .then((p) => { if (alive) setPeak(p); })
      .catch(() => { if (alive) setPeak(null); });
    return () => { alive = false; };
  }, [projectId, weekStart, polarity, JSON.stringify(filters)]);
  const isPos = polarity === "positive";
  const theme = peak?.theme ?? fallbackTheme;
  return (
    <div className="rounded-lg border border-border p-3">
      <div className={`text-xs font-medium ${isPos ? "text-pos" : "text-neg"}`}>
        {isPos ? "▲ Più positiva" : "▼ Più negativa"} · {weekStart}
      </div>
      {theme && (
        <div className="mt-1 text-xs text-muted-foreground">
          Tema: <span className="font-medium text-foreground">{theme}</span>
          {peak?.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{peak.subtheme}</span></>}
        </div>
      )}
      {peak && <div className="text-xs"><PeakTopPost post={peak.top_post} /></div>}
      <PeakSays projectId={projectId} weekStart={weekStart} filters={filters} polarity={polarity} />
    </div>
  );
}
```

3. Nel corpo di `SentimentOverTime`, sostituisci il blocco `{extremes && (<div className="mt-3 grid …">…</div>)}` (le 2 card inline attuali, righe ~51-63) con:

```tsx
        {extremes && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <SentimentPeakCard polarity="positive" weekStart={extremes.positive.week_start}
              count={extremes.positive.count} fallbackTheme={extremes.positive.theme}
              projectId={projectId} filters={filters} />
            <SentimentPeakCard polarity="negative" weekStart={extremes.negative.week_start}
              count={extremes.negative.count} fallbackTheme={extremes.negative.theme}
              projectId={projectId} filters={filters} />
          </div>
        )}
```

(Il grafico, i gradienti, il Tooltip e i `ReferenceDot` restano invariati. `count` è passato per coerenza/estensibilità anche se non mostrato — se tsc segnala `noUnusedLocals` sul parametro, rimuovilo dalle props e dalle due invocazioni.)

- [ ] **Step 9: Run vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. il nuovo test `fetchSentimentPeak`) + build tsc pulito.

- [ ] **Step 10: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/dashboard/PeakTopPost.tsx frontend/src/components/dashboard/InteractionsOverTime.tsx frontend/src/components/dashboard/SentimentOverTime.tsx
git commit -m "$(printf 'feat(dashboard): box picco sentiment (sottotema + top post con link) + PeakTopPost condiviso\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (controller)

**Spec coverage:** §1 peak_detail → Task 1 Step 3 ✓; §2 sentiment_peak_context → Step 6 ✓; §3 endpoint (404/422 polarità/422 week) → Step 9 ✓; §4 tipo+fetch → Task 2 Step 3 ✓; §5 PeakTopPost + uso in InteractionsOverTime → Step 5-6 ✓; §6 SentimentPeakCard (auto-load, tema polarity-scoped con fallback, PeakTopPost, PeakSays) → Step 8 ✓; testing (pura+endpoint+Postgres+api.test) → Task 1 Step 1/7/11 + Task 2 Step 1 ✓; edge cases (polarità vuota→top_post None, no-taxonomy, url assente) coperti dai test/PeakTopPost ✓.

**Placeholder scan:** i fixture endpoint (`seeded_project_week`, `seeded_project_positive_only`, `raw_client_other_org`) sono indicati come "riusa/estendi da test_interaction_peak.py" con istruzione esplicita — non è un placeholder di codice ma un rinvio ai fixture reali del file gemello, che l'implementer deve leggere. NON tautologici (top negativo @ang≠top positivo @bea).

**Type consistency:** `peak_detail` shape identica in themes.py, sql_summary (ritorna il dict), endpoint (`**` spread → top_post/theme/subtheme) e tipo TS `SentimentPeak`. `InteractionTopPost` riusato. `interaction_peak` shape invariata (regressione testata). `share_pct` guardia 0.0 preservata.

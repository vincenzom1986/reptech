# Onda 4 — Interazioni per tipo · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mostrare una metrica di engagement numerico (Interazioni = likes+comments+shares, con fallback all'aggregato) per tipo di conversazione, e sistemare i KPI globali che oggi mostrano 0.

**Architecture:** Una funzione pura `interactions(row)` (hybrid: componenti se presenti, altrimenti aggregato `engagement`) riusata in `post_type_breakdown`, `summarize` ed `enriched_top_authors`. Frontend: KPI relabel + caption nel pannello tipi + colonna nei Top autori. Nessuna migrazione (i componenti sono già colonne canoniche).

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TS + Vite + vitest (frontend). Test backend `pytest` (SQLite in-memory).

## Global Constraints

- **Metrica hybrid:** `interactions(row)` = `likes+comments+shares` se **almeno un** componente è non-None (anche `0` conta → niente fallback); altrimenti fallback al campo `engagement` aggregato. Funzione PURA, in `app/metrics/aggregate.py`, riusata ovunque (DRY).
- **Additivo dove possibile:** `total_engagement` e il campo `engagement` restano INVARIATI (export/AI digest fuori scope). Il KPI usa il NUOVO `total_interactions`.
- **Sostituzione mirata:** in `enriched_top_authors`, `engagement_avg` → `interactions_avg` (campo consumato SOLO dalla `TopAuthorsTable`, aggiornata nella stessa onda).
- Analytics on-the-fly su colonne canoniche (`likes/comments/shares/engagement` già in `_MENTION_COLUMNS`); **niente `raw` a query-time** (perf D2). Nessuna nuova colonna DB, nessuna migrazione.
- **NON toccare il `engagement_avg` dei TEMI** (Onda 2): è un campo DIVERSO su oggetti Theme, calcolato in `app/metrics/themes.py` (`_theme_metrics`), tipizzato in `api.ts` come `Theme.engagement_avg`, e usato in `test_themes_metrics.py` / `themesView.test.ts`. Fuori scope. Il rename `engagement_avg`→`interactions_avg` di quest'onda riguarda SOLO i Top autori (`enriched_top_authors` / `EnrichedAuthorRow` / `TopAuthorsTable`).
- Backend language-agnostic. Nessuna nuova dipendenza. Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`. Spec: `docs/superpowers/specs/2026-06-24-onda4-interazioni-per-tipo-design.md`.

---

## File Structure

**Backend (modify):**
- `backend/app/metrics/aggregate.py` — `interactions(row)` pura; `summarize` += `total_interactions`.
- `backend/app/metrics/insights.py` — `post_type_breakdown` += `interactions_total/avg`; `enriched_top_authors` `engagement_avg`→`interactions_avg`.
- Test: `backend/tests/test_interactions.py`.

**Frontend (modify):**
- `frontend/src/api.ts` — `ConversationType` += interactions; `AnalyticsSummary` += `total_interactions`; `EnrichedAuthorRow.engagement_avg`→`interactions_avg`.
- `frontend/src/components/dashboard/Dashboard.tsx` — KPI "Engagement"→"Interazioni".
- `frontend/src/components/dashboard/ConversationTypes.tsx` — caption interazioni per tipo.
- `frontend/src/components/dashboard/TopAuthorsTable.tsx` — colonna "Interaz. medie".

---

## Task 1: `interactions(row)` pura + `total_interactions` in summarize

**Files:**
- Modify: `backend/app/metrics/aggregate.py`
- Test: `backend/tests/test_interactions.py`

**Interfaces:**
- Consumes: `_num` (già in `aggregate.py`).
- Produces: `interactions(row: dict) -> float` (hybrid); `summarize(rows)` ritorna anche `total_interactions: int`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_interactions.py`:
```python
from app.metrics.aggregate import interactions, summarize


def test_interactions_sums_components_when_present():
    assert interactions({"likes": 3, "comments": 1, "shares": 2}) == 6


def test_interactions_partial_components_other_none_as_zero():
    # likes presente → usa i componenti; comments/shares None → 0; nessun fallback
    assert interactions({"likes": 5}) == 5


def test_interactions_zero_component_present_no_fallback():
    # likes=0 è PRESENTE (la colonna esiste) → niente fallback all'aggregato
    assert interactions({"likes": 0, "engagement": 99}) == 0


def test_interactions_fallback_to_engagement_when_no_components():
    assert interactions({"engagement": 42}) == 42


def test_interactions_empty_row_is_zero():
    assert interactions({}) == 0.0


def test_summarize_adds_total_interactions_and_keeps_engagement():
    rows = [{"likes": 2, "shares": 1, "engagement": 0}, {"likes": 4}]
    s = summarize(rows)
    assert s["total_interactions"] == 7        # (2+1) + 4
    assert s["total_engagement"] == 0.0        # campo aggregato grezzo INVARIATO
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interactions.py -v`
Expected: FAIL — `ImportError: cannot import name 'interactions'`.

- [ ] **Step 3: Add `interactions` and wire `total_interactions`**

In `backend/app/metrics/aggregate.py`, add the function after `_num` (around line 18):
```python
def interactions(row: dict) -> float:
    """Engagement derivato (hybrid): somma dei componenti se almeno uno è
    presente (non-None, anche 0); altrimenti fallback al campo aggregato `engagement`."""
    if any(row.get(k) is not None for k in ("likes", "comments", "shares")):
        return _num(row.get("likes")) + _num(row.get("comments")) + _num(row.get("shares"))
    return _num(row.get("engagement"))
```
In `summarize`, after the `total_engagement = ...` line (around line 27), add:
```python
    total_interactions = round(sum(interactions(r) for r in rows))
```
and in the returned dict, after `"total_engagement": total_engagement,`:
```python
        "total_interactions": total_interactions,
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interactions.py -v`
Expected: PASS (6 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/aggregate.py backend/tests/test_interactions.py
git commit -m "feat(interactions): funzione pura interactions(row) hybrid + total_interactions in summarize"
```

---

## Task 2: Interazioni per tipo + Top autori (insights.py)

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Test: `backend/tests/test_interactions.py` (aggiunge test alle funzioni)

**Interfaces:**
- Consumes: `interactions` (Task 1), `_bucket_sentiment`, `_num` (già importati in `insights.py`).
- Produces:
  - `post_type_breakdown(rows)` → ogni elemento += `interactions_total: int`, `interactions_avg: float`.
  - `enriched_top_authors(rows)` → ogni riga ha `interactions_avg` (sostituisce `engagement_avg`).

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_interactions.py`:
```python
from app.metrics.insights import enriched_top_authors, post_type_breakdown


def test_post_type_breakdown_adds_interactions():
    rows = [
        {"post_type": "reply", "likes": 2, "shares": 1, "sentiment": 0.0},
        {"post_type": "reply", "likes": 4, "sentiment": 0.0},
        {"post_type": "post", "engagement": 10, "sentiment": 1.0},  # no componenti → fallback
    ]
    out = post_type_breakdown(rows)
    reply = next(t for t in out if t["post_type"] == "reply")
    assert reply["interactions_total"] == 7      # (2+1) + 4
    assert reply["interactions_avg"] == 3.5
    post = next(t for t in out if t["post_type"] == "post")
    assert post["interactions_total"] == 10      # fallback all'aggregato


def test_enriched_top_authors_uses_interactions_avg():
    rows = [
        {"author_handle": "@a", "likes": 3, "shares": 1, "sentiment": -1.0},
        {"author_handle": "@a", "likes": 1, "sentiment": -1.0},
    ]
    out = enriched_top_authors(rows)
    a = next(x for x in out if x["author_handle"] == "@a")
    assert a["interactions_avg"] == 2.5          # (4 + 1) / 2
    assert "engagement_avg" not in a
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interactions.py -k "post_type_breakdown_adds or top_authors_uses" -v`
Expected: FAIL — `KeyError: 'interactions_total'` / `KeyError: 'interactions_avg'`.

- [ ] **Step 3: Add `interactions` to the insights import**

In `backend/app/metrics/insights.py`, change the aggregate import to include `interactions`:
```python
from app.metrics.aggregate import _bucket_sentiment, _num, interactions
```

- [ ] **Step 4: Extend `post_type_breakdown`**

In `post_type_breakdown` (around lines 179-204), add the `interactions` accumulator and output. Replace the accumulator init and the loop body / output:
```python
def post_type_breakdown(rows: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in rows:
        pt = r.get("post_type") or "unknown"
        b = acc.setdefault(pt, {"volume": 0, "pos": 0, "neu": 0, "neg": 0, "interactions": 0.0})
        b["volume"] += 1
        b["interactions"] += interactions(r)
        bucket = _bucket_sentiment(r.get("sentiment"))
        if bucket == "positive":
            b["pos"] += 1
        elif bucket == "negative":
            b["neg"] += 1
        elif bucket == "neutral":
            b["neu"] += 1
    total = len(rows)
    out = []
    for pt in _POST_TYPE_ORDER:
        if pt not in acc:
            continue
        b = acc[pt]
        out.append({
            "post_type": pt,
            "volume": b["volume"],
            "share": round(b["volume"] / total, 4) if total else 0.0,
            "sentiment": {"pos": b["pos"], "neu": b["neu"], "neg": b["neg"]},
            "interactions_total": round(b["interactions"]),
            "interactions_avg": round(b["interactions"] / b["volume"], 2) if b["volume"] else 0.0,
        })
    return out
```

- [ ] **Step 5: Update `enriched_top_authors`**

In `enriched_top_authors` (around lines 83-117): rename the internal accumulator `eng_sum` → `int_sum`, feed it from `interactions(r)`, and output `interactions_avg` instead of `engagement_avg`. Concretely:
- In the `acc.setdefault(...)` dict, change `"eng_sum": 0.0` → `"int_sum": 0.0`.
- Change the accumulation line `a["eng_sum"] += _num(r.get("engagement"))` → `a["int_sum"] += interactions(r)`.
- In the output dict, change `"engagement_avg": round(a["eng_sum"] / m, 2) if m else 0.0,` → `"interactions_avg": round(a["int_sum"] / m, 2) if m else 0.0,`.

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_interactions.py -v`
Expected: PASS (all, including Task 1's).

- [ ] **Step 6.5: Update the pre-existing top-authors test (it asserts the renamed key)**

`backend/tests/test_insights.py:69` — in `test_enriched_top_authors_breakdown_and_order`, the expected dict for `@a` contains `"engagement_avg": 2.0`. Change the KEY to `"interactions_avg": 2.0`. **The value stays `2.0`**: `@a`'s rows have no `likes/comments/shares` (only `engagement` 4.0/2.0/0.0), so `interactions` falls back to the aggregate → `(4.0+2.0+0.0)/3 = 2.0`, identical. Do NOT change any other line in that test.

```python
        "pos": 1, "neg": 2, "neu": 0, "reach_avg": 50, "interactions_avg": 2.0,
```

- [ ] **Step 7: Run the full backend suite (no regressions)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green. In particolare i test dei TEMI (`test_themes_metrics.py`, che usano `Theme.engagement_avg`) devono restare INVARIATI — se uno di essi fallisce, hai toccato per errore il campo dei temi: ripristinalo (vedi Global Constraints).

- [ ] **Step 8: Commit**

```bash
git add backend/app/metrics/insights.py backend/tests/test_interactions.py
git commit -m "feat(interactions): interazioni per tipo (post_type_breakdown) + interactions_avg nei top autori"
```

---

## Task 3: Frontend — KPI + caption pannello tipi + colonna Top autori

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Modify: `frontend/src/components/dashboard/ConversationTypes.tsx`
- Modify: `frontend/src/components/dashboard/TopAuthorsTable.tsx`

**Interfaces:**
- Consumes: backend fields from Task 1/2 (`total_interactions`, `interactions_total/avg`, `interactions_avg`).
- Produces: UI changes only.

- [ ] **Step 1: Update `api.ts` types**

In `frontend/src/api.ts`:
1. `ConversationType` — add the two fields:
```typescript
export interface ConversationType {
  post_type: string;
  volume: number;
  share: number;
  sentiment: { pos: number; neu: number; neg: number };
  interactions_total: number;
  interactions_avg: number;
}
```
2. `AnalyticsSummary` — add `total_interactions: number;` (e.g. after `total_engagement`):
```typescript
  total_engagement: number;
  total_interactions: number;
```
3. `EnrichedAuthorRow` — rename `engagement_avg` → `interactions_avg`:
```typescript
export interface EnrichedAuthorRow {
  author_handle: string | null; channel: string | null; mentions: number;
  pos: number; neg: number; neu: number; reach_avg: number; interactions_avg: number;
}
```

- [ ] **Step 2: Relabel the Dashboard KPI**

In `frontend/src/components/dashboard/Dashboard.tsx`, change the Engagement KPI line:
```tsx
        <Kpi label="Interazioni" value={summary.total_interactions.toLocaleString("it-IT")} />
```
(was `<Kpi label="Engagement" value={summary.total_engagement.toLocaleString("it-IT")} />`)

- [ ] **Step 3: Add the interactions caption to `ConversationTypes`**

In `frontend/src/components/dashboard/ConversationTypes.tsx`, inside the `<li>`, add a caption after the sentiment mini-split `<div>` (after line 29, before `</li>`):
```tsx
                <div className="ml-32 text-[11px] text-muted-foreground">
                  ⌀ {d.interactions_avg} interazioni · {d.interactions_total.toLocaleString("it-IT")} tot
                </div>
```

- [ ] **Step 4: Update the Top autori column**

In `frontend/src/components/dashboard/TopAuthorsTable.tsx`:
1. Change the header cell `<th className="py-1.5 text-right font-medium">Eng. medio</th>` → `<th className="py-1.5 text-right font-medium">Interaz. medie</th>`.
2. Change the value cell `<td className="py-1.5 text-right">{a.engagement_avg}</td>` → `<td className="py-1.5 text-right">{a.interactions_avg}</td>`.

- [ ] **Step 5: Typecheck + build + full frontend tests**

Run: `cd frontend && npm run build && npm test`
Expected: build clean (strict tsc — confirms the `EnrichedAuthorRow` rename has no stray `engagement_avg` consumers); all vitest tests pass.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/dashboard/Dashboard.tsx frontend/src/components/dashboard/ConversationTypes.tsx frontend/src/components/dashboard/TopAuthorsTable.tsx
git commit -m "feat(interactions): KPI Interazioni + caption per tipo + colonna Top autori"
```

---

## Task 4 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 2: Frontend tests + build**

Run: `cd frontend && npm test && npm run build`
Expected: all vitest pass; build clean.

---

## Task 5 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1: Ricostruisci il backend di verifica** (nessuna migrazione, ma serve il nuovo codice):
`docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`.

- [ ] **Step 2: API** — `curl -s "http://localhost:8001/projects/3/analytics/summary"` → `total_interactions` > 0 e `conversation_types[].interactions_total/avg` valorizzati (atteso: likes 7354 + shares 1495 → interazioni > 0).

- [ ] **Step 3: Browser** (frontend :5199) → progetto "test" → Dashboard: KPI **"Interazioni"** non-zero; pannello **"Tipo di conversazione"** con la caption "⌀ … interazioni · … tot" per tipo; **Top autori** colonna "Interaz. medie" valorizzata. Screenshot.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 funzione `interactions` hybrid → Task 1. ✓
- §2 `total_interactions` in summarize → Task 1. ✓
- §2 interactions per tipo (post_type_breakdown) → Task 2. ✓
- §2 `engagement_avg`→`interactions_avg` (top autori) → Task 2. ✓
- §3 KPI relabel + caption pannello + colonna Top autori + api types → Task 3. ✓
- §4 testing (interactions hybrid incl. fallback/0-present, breakdown, top autori, summarize invariato) → Task 1/2 + Task 4/5. ✓

**Placeholder scan:** nessun TBD/TODO; codice/comandi concreti. ✓

**Type consistency:** `interactions(row) -> float` (Task 1) usato in Task 2; `interactions_total/avg` (Task 2 backend) ↔ `ConversationType` (Task 3); `total_interactions` (Task 1) ↔ `AnalyticsSummary` (Task 3); `interactions_avg` rinominato coerente tra `enriched_top_authors` (Task 2), `EnrichedAuthorRow` e `TopAuthorsTable` (Task 3). `total_engagement` mai toccato (Global Constraints). ✓

**Nota regressioni:** Task 2 Step 7 verifica esplicitamente che eventuali test pre-esistenti su `engagement_avg` dei top autori vengano aggiornati a `interactions_avg` (il campo è rinominato).

# Interazioni-picco spiegato — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Spiegare la settimana di picco del pannello "Interazioni nel tempo" in modo deterministico: spaccato tipo (like/commenti/condivisioni) + post più interagito con link + tema/sottotema.

**Architecture:** Pura `interaction_peak` in `themes.py` (usa `assign_themes`/`word_cloud`/`interactions`) + fetch `_interaction_peak_rows` + wrapper `interaction_peak_context` (specchio di `peak_context`) + endpoint lazy; frontend `InteractionsOverTime` auto-carica il breakdown sotto il grafico.

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, pytest, vitest.

## Global Constraints
- **Deterministico, NO LLM, nessuna migrazione, nessuna dipendenza.** Il **link al top post** è l'elemento centrale.
- `interaction_peak(rows, taxonomy, name_by_id)` va in **`themes.py`** (usa `assign_themes` → mettendola in insights si creerebbe il ciclo insights↔themes). Import da estendere in themes: `interactions` (aggregate), `word_cloud` (insights).
- Shape endpoint: `{week_start, total, likes, comments, shares, top_post:{author_handle,text,url,interactions,share_pct}|null, theme|null, subtheme|null}`. `share_pct = round(top_int/total*100,1)` (0 se total 0). `text` troncato a 140. `subtheme` = keyword più frequente del tema dominante (word-boundary; None se no taxonomy). `theme` = tema dominante (`assign_themes`), fallback `word_cloud` top term.
- Endpoint `GET /analytics/interaction-peak?week_start=&<filtri>`: `_require_project` (404 cross-org), `week_start` non-ISO → 422. Lazy, nessun LLM.
- **SMOKE POSTGRES OBBLIGATORIO** (nuovo fetch `_interaction_peak_rows` + datetime): driver `postgresql+psycopg://` (v3, NON psycopg2), throwaway :5544.
- Frontend: `InteractionsOverTime` auto-carica il picco (marker max) via `useEffect`; NIENTE component-test (no jsdom) → vitest + build; link `target=_blank rel="noopener noreferrer"`.
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/themes.py` — `interaction_peak` (Task 1).
- `backend/app/metrics/sql_summary.py` — `_interaction_peak_rows` + `interaction_peak_context` (Task 1).
- `backend/app/api/analytics.py` — endpoint (Task 1).
- `backend/tests/test_interaction_peak.py` (Task 1).
- `frontend/src/api.ts` + `InteractionsOverTime.tsx` + `Dashboard.tsx` + `api.test.ts` (Task 2).

---

### Task 1: backend — pura + fetch + endpoint

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Modify: `backend/app/metrics/sql_summary.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_interaction_peak.py` (create)

**Interfaces:**
- Produces: `interaction_peak(rows, taxonomy, name_by_id) -> dict`; `interaction_peak_context(db, project_id, week_start, frm, to, channel, exclude_spam, exclude_duplicates) -> dict`; endpoint `GET /analytics/interaction-peak`.

- [ ] **Step 1: test** — crea `backend/tests/test_interaction_peak.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.themes import interaction_peak
from app.models import Project, Mention, Organization


def test_interaction_peak_pure():
    rows = [
        {"text": "caffè buono", "author_handle": "@a", "url": "http://x/1", "likes": 100, "comments": 10, "shares": 5, "sentiment": 0.5},
        {"text": "colazione top", "author_handle": "@b", "url": "http://x/2", "likes": 3, "comments": 0, "shares": 0, "sentiment": 0.2},
    ]
    tax = [{"id": "colazione", "name": "Colazione", "keywords": ["colazione", "caffè"]}]
    r = interaction_peak(rows, tax, {"colazione": "Colazione"})
    assert r["likes"] == 103 and r["comments"] == 10 and r["shares"] == 5
    assert r["total"] == 118
    tp = r["top_post"]
    assert tp["author_handle"] == "@a" and tp["url"] == "http://x/1"
    assert tp["interactions"] == 115 and tp["share_pct"] == round(115 / 118 * 100, 1)
    assert r["theme"] == "Colazione"
    assert r["subtheme"] == "colazione"   # 1ª keyword che raggiunge il max conteggio (tie-break d'ordine)


def test_interaction_peak_empty():
    r = interaction_peak([], None, {})
    assert r["total"] == 0 and r["top_post"] is None and r["theme"] is None and r["subtheme"] is None


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IP", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="caffè buono", author_handle="@a", url="http://x/1",
                      likes=100, comments=10, shares=5, sentiment=0.5, channel="tw",
                      published_at=datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, text="colazione", author_handle="@b", url="http://x/2",
                      likes=3, sentiment=0.2, channel="tw",
                      published_at=datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_interaction_peak_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/interaction-peak", params={"week_start": "2026-01-05"})
    assert r.status_code == 200
    b = r.json()
    assert b["week_start"] == "2026-01-05"
    assert b["likes"] == 103 and b["total"] == 118
    assert b["top_post"]["author_handle"] == "@a" and b["top_post"]["url"] == "http://x/1"


def test_interaction_peak_bad_week_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/interaction-peak", params={"week_start": "nope"})
    assert r.status_code == 422


def test_interaction_peak_cross_org_404(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        o = Organization(name="Other"); s.add(o); s.flush()
        p = Project(name="X", org_id=o.id); s.add(p); s.flush(); other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/interaction-peak", params={"week_start": "2026-01-05"})
    assert r.status_code == 404
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_interaction_peak.py -q`
Expected: FAIL (`interaction_peak`/endpoint non esistono).

- [ ] **Step 3: pura in `themes.py`** — in `backend/app/metrics/themes.py`:
  1. Estendi gli import:
```python
from app.metrics.aggregate import _bucket_sentiment, _num, interactions
from app.metrics.insights import week_start, normalize_media_type, word_cloud
```
  2. In fondo al file aggiungi:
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
    return {"total": total, "likes": likes, "comments": comments, "shares": shares,
            "top_post": top_post, "theme": theme, "subtheme": subtheme}
```

- [ ] **Step 4: fetch + wrapper in `sql_summary.py`** — in `backend/app/metrics/sql_summary.py`:
  1. Estendi l'import da themes:
```python
from app.metrics.themes import assign_themes, interaction_peak
```
  2. Vicino a `_peak_week_rows`/`peak_context` aggiungi:
```python
def _interaction_peak_rows(db: Session, conds: list, week_start_str: str, week_end: str) -> list[dict]:
    frm = datetime.combine(date.fromisoformat(week_start_str), time.min, tzinfo=timezone.utc)
    to = datetime.combine(date.fromisoformat(week_end), time.max, tzinfo=timezone.utc)
    stmt = (
        select(Mention.text, Mention.sentiment, Mention.published_at, Mention.likes,
               Mention.comments, Mention.shares, Mention.author_handle, Mention.url)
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
                       "author_handle": r.author_handle, "url": r.url})
    return result


def interaction_peak_context(db: Session, project_id: int, week_start: str,
                             frm: str | None, to: str | None, channel: str | None,
                             exclude_spam: bool = True, exclude_duplicates: bool = True) -> dict:
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)
    rows = _interaction_peak_rows(db, conds, week_start, _week_end(week_start))
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    return interaction_peak(rows, taxonomy, name_by_id)
```

- [ ] **Step 5: endpoint in `analytics.py`** — in `backend/app/api/analytics.py`:
  1. Estendi l'import:
```python
from app.metrics.sql_summary import sql_summary, peak_context, interaction_peak_context, _load_taxonomy
```
  2. Dopo l'endpoint `peak_summary`, aggiungi:
```python
@router.get("/projects/{project_id}/analytics/interaction-peak")
def interaction_peak_summary(
    project_id: int,
    week_start: str = Query(...),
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
    return {"week_start": week_start,
            **interaction_peak_context(db, project_id, week_start, frm, to, channel, exclude_spam, exclude_duplicates)}
```

- [ ] **Step 6: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_interaction_peak.py -q`
Expected: PASS (5 test).

- [ ] **Step 7: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/themes.py backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_interaction_peak.py
git commit -m "$(printf 'feat(analytics): interaction-peak deterministico (spaccato + top post + tema/sottotema)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: frontend — tipo + fetch + pannello picco

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/dashboard/InteractionsOverTime.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Consumes: endpoint `GET /analytics/interaction-peak` (Task 1).

- [ ] **Step 1: test** — APPENDI a `frontend/src/api.test.ts`:
```ts
import { fetchInteractionPeak } from "./api";

test("fetchInteractionPeak builds the interaction-peak URL with week_start + filters", async () => {
  const fake = { week_start: "2026-01-05", total: 0, likes: 0, comments: 0, shares: 0, top_post: null, theme: null, subtheme: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchInteractionPeak(3, "2026-01-05", { channel: "x" });
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/3/analytics/interaction-peak");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-01-05");
});
```

- [ ] **Step 2: esegui → fallisce**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: FAIL (`fetchInteractionPeak` non esiste).

- [ ] **Step 3: tipo + fetch** — in `frontend/src/api.ts` aggiungi (vicino a `InteractionWeekPoint`):
```ts
export interface InteractionTopPost { author_handle: string; text: string; url: string | null; interactions: number; share_pct: number }
export interface InteractionPeak {
  week_start: string; total: number; likes: number; comments: number; shares: number;
  top_post: InteractionTopPost | null; theme: string | null; subtheme: string | null;
}

export async function fetchInteractionPeak(projectId: number, weekStart: string, filters: AnalyticsFilters = {}): Promise<InteractionPeak> {
  const base = qs(filters);
  const sep = base ? "&" : "?";
  const r = await apiFetch(`/projects/${projectId}/analytics/interaction-peak${base}${sep}week_start=${encodeURIComponent(weekStart)}`);
  if (!r.ok) throw new Error(`fetchInteractionPeak failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: esegui → passa**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: pannello in `InteractionsOverTime.tsx`** — sostituisci l'INTERO file con:
```tsx
import { useEffect, useState } from "react";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { AnalyticsFilters, InteractionPeak, InteractionWeekPoint, fetchInteractionPeak } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { minMax } from "@/lib/extrema";

export function InteractionsOverTime({ data, projectId, filters }: { data: InteractionWeekPoint[]; projectId: number; filters: AnalyticsFilters }) {
  const ext = minMax(data, "interactions", "week_start");
  const peakWeek = ext.max?.label ?? null;
  const [peak, setPeak] = useState<InteractionPeak | null>(null);
  useEffect(() => {
    if (!peakWeek) { setPeak(null); return; }
    let alive = true;
    fetchInteractionPeak(projectId, peakWeek, filters)
      .then((p) => { if (alive) setPeak(p); })
      .catch(() => { if (alive) setPeak(null); });
    return () => { alive = false; };
  }, [projectId, peakWeek, JSON.stringify(filters)]);
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Interazioni nel tempo</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={data} margin={{ left: -20, right: 8, top: 12 }}>
                <defs>
                  <linearGradient id="gradInter" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="hsl(var(--chart))" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="hsl(var(--chart))" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <Tooltip content={({ active, label, payload }: TooltipProps<number, string>) => {
                  if (!active || !payload?.length) return null;
                  return (
                    <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                      <div className="font-medium">{String(label)}</div>
                      <div className="text-muted-foreground">{Number(payload[0].value).toLocaleString("it-IT")} interazioni</div>
                    </div>
                  );
                }} />
                <Area type="monotone" dataKey="interactions" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="url(#gradInter)" dot={false} />
                {ext.max && (
                  <ReferenceDot x={ext.max.label} y={ext.max.value} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5}
                    label={{ value: `max ${ext.max.value.toLocaleString("it-IT")}`, position: "top", fill: "hsl(var(--pos))", fontSize: 10 }} />
                )}
              </AreaChart>
            </ResponsiveContainer>
            {peak && peakWeek && (
              <div className="mt-3 rounded-lg border border-border p-3 text-xs">
                <div className="font-medium">Picco: {peakWeek} · {peak.total.toLocaleString("it-IT")} interazioni</div>
                <div className="mt-1 text-muted-foreground">
                  Like {peak.likes.toLocaleString("it-IT")} · Commenti {peak.comments.toLocaleString("it-IT")} · Condivisioni {peak.shares.toLocaleString("it-IT")}
                </div>
                {peak.top_post && (
                  <div className="mt-1">
                    Post più interagito: <span className="font-medium">{peak.top_post.author_handle}</span> — «{peak.top_post.text}» · {peak.top_post.interactions.toLocaleString("it-IT")} interazioni ({peak.top_post.share_pct}% del totale)
                    {peak.top_post.url && (
                      <> · <a href={peak.top_post.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
                    )}
                  </div>
                )}
                {peak.theme && (
                  <div className="mt-1 text-muted-foreground">
                    Tema: <span className="font-medium text-foreground">{peak.theme}</span>
                    {peak.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{peak.subtheme}</span></>}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 6: Dashboard passa le props** — in `frontend/src/components/dashboard/Dashboard.tsx`, sostituisci:
```tsx
      <InteractionsOverTime data={summary.weekly_interactions} />
```
con:
```tsx
      <InteractionsOverTime data={summary.weekly_interactions} projectId={projectId} filters={filters} />
```

- [ ] **Step 7: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test verdi + build OK (tsc: `InteractionPeak`/`fetchInteractionPeak`, props InteractionsOverTime, useEffect tipato). NIENTE component-test.

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/dashboard/InteractionsOverTime.tsx frontend/src/components/dashboard/Dashboard.tsx frontend/src/api.test.ts
git commit -m "$(printf 'feat(dashboard): spiegazione del picco Interazioni (spaccato + link top post)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** pura `interaction_peak` → Task 1 Step 3; fetch/wrapper → Step 4; endpoint → Step 5; tipo/fetch → Task 2 Step 3; pannello auto-load + link → Step 5; Dashboard props → Step 6. Smoke Postgres nella verifica pre-merge.

**Placeholder scan:** codice completo (pura + fetch + endpoint + intero componente + test). Nessun TBD.

**Type consistency:** shape endpoint == `InteractionPeak` frontend (`top_post` con `author_handle/text/url/interactions/share_pct`, `theme`/`subtheme` nullable); `interaction_peak(rows,taxonomy,name_by_id)` ↔ `interaction_peak_context` ↔ endpoint; `fetchInteractionPeak(projectId, weekStart, filters)` ↔ pannello.

**Rischi:** (a) ciclo import: `interaction_peak` in themes.py (usa assign_themes locale, word_cloud/interactions da insights/aggregate → stessa direzione, no ciclo); sql_summary importa interaction_peak da themes (già importa assign_themes). (b) Postgres: nuovo fetch `_interaction_peak_rows` (SELECT + WHERE, no GROUP BY) + strip tz → smoke Postgres obbligatorio. (c) determinismo: nessun LLM; una via (fetch+puro). (d) `total==0` → share_pct 0, nessuna div-per-zero. (e) frontend auto-load keyed su `[projectId, peakWeek, JSON.stringify(filters)]` con guard `alive` (no setState post-unmount); errore→pannello nascosto. (f) endpoint additivo, nessun consumer esistente toccato.

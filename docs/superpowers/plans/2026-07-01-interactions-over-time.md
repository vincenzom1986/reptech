# Interazioni nel tempo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere una serie settimanale "interazioni nel tempo" al summary (pura + mirror SQL byte-identico) e un pannello Dashboard, come sostituto di reach-nel-tempo.

**Architecture:** Funzione pura oracolo `weekly_interactions` (somma dell'ibrido `interactions()` per settimana) + calcolo in `sql_summary.temporal()` (day-level `sum(_INTERACTIONS)` → rollup settimana già presente → round una-volta) esposto come `summary.weekly_interactions`; pannello frontend `InteractionsOverTime` (AreaChart + marker max).

**Tech Stack:** FastAPI, SQLAlchemy, React+TS (Recharts), pytest, vitest.

## Global Constraints
- **Parità pura==SQL byte-identica**: `weekly_interactions(rows)` == `sql_summary(...)["weekly_interactions"]`. L'ibrido per-riga riusa `interactions()` (pura) e `_INTERACTIONS` (SQL), già in parità per `total_interactions`. Round UNA volta per settimana su entrambi i lati (il SQL somma float per giorno, non arrotonda per giorno).
- Metrica = **totale interazioni per settimana** (SUM). Settimana senza interazioni → 0.
- Shape **additiva** (`weekly_interactions` in più) → consumer esistenti (pptx/excel/ask/digest) intatti. Nessuna migrazione, nessuna dipendenza.
- **Smoke Postgres OBBLIGATORIO** (tocca il GROUP BY di `temporal`; Postgres severo su GROUP BY).
- Frontend: NIENTE component-test (no jsdom) → `vitest`+`build`.
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/insights.py` — `weekly_interactions` (Task 1).
- `backend/app/metrics/sql_summary.py` — `temporal()` + `sql_summary` out (Task 1).
- `backend/tests/{test_insights.py (append), test_sql_summary.py (_oracle_full), test_weekly_interactions_parity.py (new)}` (Task 1).
- `frontend/src/api.ts` + `frontend/src/components/dashboard/InteractionsOverTime.tsx` (new) + `Dashboard.tsx` (Task 2).

---

### Task 1: backend — weekly_interactions puro + mirror SQL + parità

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Modify: `backend/app/metrics/sql_summary.py`
- Modify: `backend/tests/test_insights.py` (append), `backend/tests/test_sql_summary.py` (`_oracle_full`)
- Test: `backend/tests/test_weekly_interactions_parity.py` (create)

**Interfaces:**
- Produces: `weekly_interactions(rows) -> list[{week_start, interactions}]`; `summary["weekly_interactions"]`.

- [ ] **Step 1: test** — APPENDI a `backend/tests/test_insights.py`:
```python
from app.metrics.insights import weekly_interactions


def _irow(day, likes=0, comments=0, shares=0):
    return {"published_at": f"{day}T00:00:00+00:00", "likes": likes, "comments": comments,
            "shares": shares, "engagement": None, "text": "", "channel": "x"}


def test_weekly_interactions_sums_hybrid_per_week():
    rows = [
        _irow("2026-05-04", likes=3, comments=1),   # settimana 05-04 → 4
        _irow("2026-05-06", shares=2),              # settimana 05-04 → 2
        _irow("2026-05-11", likes=10),              # settimana 05-11 → 10
        {"published_at": None, "likes": 999},       # senza published_at → escluso
    ]
    assert weekly_interactions(rows) == [
        {"week_start": "2026-05-04", "interactions": 6},
        {"week_start": "2026-05-11", "interactions": 10},
    ]
```
E crea `backend/tests/test_weekly_interactions_parity.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import weekly_interactions
from app.metrics.sql_summary import sql_summary
from app.models import Project, Mention


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="WI", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="a", channel="tw", likes=5, comments=2, shares=1,
                      published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)))   # 05-04 → 8
        s.add(Mention(project_id=p.id, text="b", channel="tw", likes=3, comments=0, shares=0,
                      published_at=datetime(2026, 5, 6, tzinfo=timezone.utc)))   # 05-04 → 3
        s.add(Mention(project_id=p.id, text="c", channel="tw", likes=10, comments=0, shares=0,
                      published_at=datetime(2026, 5, 11, tzinfo=timezone.utc)))  # 05-11 → 10
        s.commit()
        return p.id


def test_weekly_interactions_parity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        got = sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0})["weekly_interactions"]
        rows = _fetch_rows(db, pid, None, None, None)
        expected = weekly_interactions(rows)
    assert got == expected
    assert got == [{"week_start": "2026-05-04", "interactions": 11},
                   {"week_start": "2026-05-11", "interactions": 10}]
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_insights.py tests/test_weekly_interactions_parity.py -q`
Expected: FAIL — `weekly_interactions` non esiste; `sql_summary(...)["weekly_interactions"]` KeyError.

- [ ] **Step 3: funzione pura** — in `backend/app/metrics/insights.py`, subito DOPO `weekly_volume` (che termina con `return [{"week_start": w, "volume": v} for w, v in sorted(acc.items())]`), aggiungi:
```python
def weekly_interactions(rows: list[dict]) -> list[dict]:
    acc: dict[str, float] = defaultdict(float)
    for r in rows:
        pub = r.get("published_at")
        if not pub:
            continue
        acc[week_start(pub)] += interactions(r)
    return [{"week_start": w, "interactions": round(v)} for w, v in sorted(acc.items())]
```
(`interactions`, `week_start`, `defaultdict` sono già importati/definiti in insights.py.)

- [ ] **Step 4: mirror SQL in `temporal()`** — in `backend/app/metrics/sql_summary.py::temporal`:
  1. Nel `select(...)` day-level, dopo `pos.label("pos"), neg.label("neg"), neu.label("neu"),` aggiungi:
```python
            func.coalesce(func.sum(_INTERACTIONS), 0).label("inter"),
```
  2. Nel dict del comprehension `daily = sorted(({...} for r in rows), ...)`, aggiungi la chiave `"inter"`:
```python
    daily = sorted(({"date": r.day, "vol": int(r.vol), "sent_sum": float(r.sent_sum),
                     "sent_cnt": int(r.sent_cnt), "pos": int(r.pos), "neg": int(r.neg), "neu": int(r.neu),
                     "inter": float(r.inter)}
                    for r in rows), key=lambda d: d["date"])
```
  3. Nel rollup settimanale, aggiungi `wk_inter`. Sostituisci:
```python
    wk_vol: dict[str, int] = {}
    wk_sent: dict[str, dict] = {}
    for d in daily:
        w = week_start(d["date"])
        wk_vol[w] = wk_vol.get(w, 0) + d["vol"]
        acc = wk_sent.setdefault(w, {"positive": 0, "negative": 0, "neutral": 0})
        acc["positive"] += d["pos"]; acc["negative"] += d["neg"]; acc["neutral"] += d["neu"]
```
con:
```python
    wk_vol: dict[str, int] = {}
    wk_sent: dict[str, dict] = {}
    wk_inter: dict[str, float] = {}
    for d in daily:
        w = week_start(d["date"])
        wk_vol[w] = wk_vol.get(w, 0) + d["vol"]
        wk_inter[w] = wk_inter.get(w, 0.0) + d["inter"]
        acc = wk_sent.setdefault(w, {"positive": 0, "negative": 0, "neutral": 0})
        acc["positive"] += d["pos"]; acc["negative"] += d["neg"]; acc["neutral"] += d["neu"]
```
  4. Dopo la costruzione di `weekly_trend` / `sentiment_over_time`, aggiungi:
```python
    weekly_interactions = [{"week_start": w, "interactions": round(v)} for w, v in sorted(wk_inter.items())]
```
  5. Nel `return` di `temporal`, aggiungi la chiave:
```python
    return {"trend": trend, "weekly_trend": weekly_trend,
            "sentiment_over_time": sentiment_over_time, "peaks": peaks,
            "weekly_interactions": weekly_interactions}
```

- [ ] **Step 5: esporre nel summary** — in `backend/app/metrics/sql_summary.py::sql_summary`, nel dict `out`, dopo `"weekly_trend": temp["weekly_trend"],` aggiungi:
```python
        "weekly_interactions": temp["weekly_interactions"],
```

- [ ] **Step 6: allineare l'oracolo di parità** — in `backend/tests/test_sql_summary.py::_oracle_full`:
  1. Aggiungi `weekly_interactions` all'import da `app.metrics.insights` (la riga che importa `weekly_volume, detect_peaks, sentiment_over_time, ...`).
  2. Dopo `s["weekly_trend"] = weekly_volume(rows)` (o riga equivalente che popola le serie), aggiungi:
```python
    s["weekly_interactions"] = weekly_interactions(rows)
```

- [ ] **Step 7: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_insights.py tests/test_weekly_interactions_parity.py tests/test_sql_summary.py -q`
Expected: PASS (nuovi + `test_sql_summary_full_parity` verde con la chiave aggiunta all'oracolo).

- [ ] **Step 8: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 9: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_insights.py backend/tests/test_sql_summary.py backend/tests/test_weekly_interactions_parity.py
git commit -m "$(printf 'feat(analytics): serie settimanale interazioni (pura + mirror SQL parita)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: frontend — tipo + pannello InteractionsOverTime

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/components/dashboard/InteractionsOverTime.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `summary.weekly_interactions` (Task 1).

- [ ] **Step 1: tipo** — in `frontend/src/api.ts`:
  1. Vicino a `WeeklyPoint` (`export interface WeeklyPoint { week_start: string; volume: number }`), aggiungi:
```ts
export interface InteractionWeekPoint { week_start: string; interactions: number }
```
  2. In `AnalyticsSummary`, dopo `weekly_trend: WeeklyPoint[];`, aggiungi:
```ts
  weekly_interactions: InteractionWeekPoint[];
```

- [ ] **Step 2: componente** — crea `frontend/src/components/dashboard/InteractionsOverTime.tsx`:
```tsx
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { InteractionWeekPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { minMax } from "@/lib/extrema";

export function InteractionsOverTime({ data }: { data: InteractionWeekPoint[] }) {
  const ext = minMax(data, "interactions", "week_start");
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Interazioni nel tempo</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>
        ) : (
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
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: render in Dashboard** — in `frontend/src/components/dashboard/Dashboard.tsx`:
  1. Aggiungi l'import (accanto a `import { VolumePeaks } from "./VolumePeaks";`):
```tsx
import { InteractionsOverTime } from "./InteractionsOverTime";
```
  2. Subito DOPO la riga `<VolumePeaks ... />`, aggiungi:
```tsx
      <InteractionsOverTime data={summary.weekly_interactions} />
```

- [ ] **Step 4: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: `InteractionWeekPoint`, `weekly_interactions` nel tipo, `minMax`/Recharts tipati). (Nessun component-test: no jsdom.)

- [ ] **Step 5: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/dashboard/InteractionsOverTime.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(dashboard): pannello Interazioni nel tempo (AreaChart + marker max)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** pura `weekly_interactions` → Task 1 Step 3; mirror SQL in `temporal` + chiave summary → Step 4-5; oracolo parità → Step 6; tipo frontend → Task 2 Step 1; pannello → Step 2; Dashboard → Step 3. Test pura + parità (non tautologica) → Step 1. Smoke Postgres richiesto nella verifica pre-merge.

**Placeholder scan:** ogni step ha codice completo e comandi con output atteso. Nessun TBD.

**Type consistency:** `weekly_interactions(rows)->[{week_start,interactions}]` (pura) == chiave SQL `weekly_interactions` (round una-volta su entrambi); `InteractionWeekPoint{week_start,interactions}` (frontend) ↔ payload; `minMax(data,"interactions","week_start")` → `ext.max.{value,label}` (stessa firma usata in VolumePeaks per volume).

**Rischi:** (a) parità: SQL somma `_INTERACTIONS` float per giorno (non arrotondato) → rollup settimana → `round()` una-volta = pura (`interactions(r)` sommato per settimana poi `round()`); `interactions`==`_INTERACTIONS` per riga già consolidato. (b) `test_sql_summary_full_parity` NON regredisce solo se `_oracle_full` è aggiornato con la nuova chiave (Step 6 obbligatorio, altrimenti dict diseguali). (c) shape additiva → pptx/excel/ask/digest leggono altre chiavi, intatti. (d) Postgres GROUP BY: `func.sum(_INTERACTIONS)` è su un `case` di colonne piane (no espressioni non-raggruppate) → Postgres-safe; **smoke Postgres obbligatorio** comunque. (e) frontend `--chart` var e `minMax` già usati in VolumePeaks → coerenti; empty state su `data.length===0`.

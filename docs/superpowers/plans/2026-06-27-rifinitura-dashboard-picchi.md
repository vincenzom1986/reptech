# Rifinitura Dashboard — temi sui picchi + % tipo conversazione (onda ⑥) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tooltip con tema/fattore sui marker max/min di Indici/Volume/Sentiment (temi calcolati dal backend), fallback ai max/min quando non ci sono picchi k-sigma, e % sentiment nel "Tipo di conversazione".

**Architecture:** Backend: estremi (max/min) con tema per gli indici (`sql_indices`, sostituisce il `peak` singolo di onda ④) e per il volume/sentiment settimanale (`sql_summary`), riusando `_peak_week_rows`/`_top_theme`/`_peak_theme`. Frontend: tooltip Recharts custom sui marker, pannello Volume con fallback ai max/min, marker sentiment, % nei tipi.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, React + TS + Recharts + Tailwind, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict, pulita).
- **Temi sempre dal backend** (riuso `_top_theme`/`_peak_week_rows`/`_peak_theme`; tassonomia → tema, fallback word-cloud keyword). Tutto **additivo**; `extremes` sostituisce `peak` (consumatore unico = `IndexCard`). Nessuna migrazione, nessuna dipendenza nuova.
- **Indici:** per indice `extremes: {max:{date,driver,theme}, min:{date,driver,theme}} | null` (null se `insufficient_data`). `max.date`=`series_peak_date` (max valore, tie→data recente); `min.date`=`series_trough_date` (min valore, tie→data recente). Driver Visibilità=`visibility_peak_driver`; Impatto=`"positive"` se value≥0 altrimenti `"negative"`.
- **Volume:** `weekly_extremes: {max:{week_start,volume,theme}, min:{week_start,volume,theme}} | null`. **Sentiment:** `sentiment_extremes: {positive:{week_start,count,theme}, negative:{week_start,count,theme}} | null`. Tema settimana via `_top_theme(_peak_week_rows(db, conds, week_start, week_end), …)`, `week_end = week_start + 6 giorni`.
- **% tipo conversazione:** `{pos%} pos · {neu%} neu · {neg%} neg` su `pos+neu+neg` (intero).
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Backend — indici: estremi max/min con tema (`sql_indices`)

**Files:**
- Modify: `backend/app/metrics/indices.py` (aggiunge `series_trough_date`, rimuove `series_extreme_date`)
- Modify: `backend/app/metrics/sql_indices.py` (`peak` → `extremes{max,min}`)
- Test: `backend/tests/test_index_peaks.py` (adatta), `backend/tests/test_analytics_indices_api.py`

**Interfaces:**
- Consumes: `series_peak_date`, `visibility_peak_driver`, `_peak_theme`, `_load_taxonomy` (esistenti in indices.py/sql_indices.py).
- Produces: `series_trough_date(series) -> str|None`; `sql_indices` ritorna `extremes` per indice (vedi Global Constraints).

- [ ] **Step 1: Update the pure-function test**

In `backend/tests/test_index_peaks.py`: **rimuovi** il test `test_series_extreme_date_absdev_tie_min` e la relativa import di `series_extreme_date`; **aggiungi** il test del trough (lascia l'import a `from app.metrics.indices import series_peak_date, series_trough_date, visibility_peak_driver`):
```python
def test_series_trough_date_min_tie_latest():
    s = [{"date": "2026-05-01", "value": 9.0}, {"date": "2026-05-03", "value": 2.0}, {"date": "2026-05-02", "value": 2.0}]
    assert series_trough_date(s) == "2026-05-03"  # min 2.0 → data più recente
    assert series_trough_date([]) is None
```

- [ ] **Step 2: Run it (fails)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py -v`
Expected: FAIL — `ImportError: cannot import name 'series_trough_date'`.

- [ ] **Step 3: Edit `indices.py`**

In `backend/app/metrics/indices.py`: **rimuovi** la funzione `series_extreme_date` (non più usata). **Aggiungi** in fondo:
```python
def series_trough_date(series: list[dict]) -> str | None:
    """Data del valore minimo nella serie; in caso di parità, la data più recente."""
    if not series:
        return None
    lo = min(p["value"] for p in series)
    return max(p["date"] for p in series if p["value"] == lo)
```

- [ ] **Step 4: Update the endpoint test**

In `backend/tests/test_analytics_indices_api.py` (o `test_index_peaks.py` dove sta il test endpoint dei picchi): sostituisci le asserzioni su `peak` con `extremes`. Il test seedato a 2 giorni (onda ④) ora deve verificare:
```python
def test_indices_extremes_visibility_and_reputational(client, db_engine):
    pid = _seed_two_days(db_engine)  # helper onda 4: d1 reach alto+sent +0.5 'eni', d2 reach basso+sent -1.0 'protesta'
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    vex = body["visibility"]["extremes"]
    assert vex["max"]["date"] == "2026-05-01" and vex["max"]["driver"] == "reach" and vex["max"]["theme"] == "Energia"
    assert vex["min"]["date"] == "2026-05-02"
    rex = body["reputational_impact"]["extremes"]
    assert rex["min"]["driver"] == "negative"        # giorno più negativo
    assert rex["max"]["driver"] == "positive"


def test_indices_extremes_null_when_insufficient(client, db_engine):
    # 1 giorno solo → insufficient → extremes null su entrambi
    from sqlalchemy.orm import sessionmaker
    from datetime import datetime, timezone
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="One"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", text="eni", sentiment=1.0, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["visibility"]["extremes"] is None and body["reputational_impact"]["extremes"] is None
```
(Se nel file onda ④ esistono `test_indices_peak_*` con `["peak"]`, rinominali/riscrivili come sopra — il campo `peak` non esiste più.)

- [ ] **Step 5: Edit `sql_indices.py`**

Estendi l'import da `app.metrics.indices` per includere `series_trough_date` e **togliere** `series_extreme_date`:
```python
from app.metrics.indices import series_peak_date, series_trough_date, visibility_index, visibility_peak_driver
```
Aggiungi due helper (dopo `_peak_theme`):
```python
def _vis_extreme(components, weights, date, db, conds, taxonomy, name_by_id) -> dict:
    return {"date": date, "driver": visibility_peak_driver(components, weights, date),
            "theme": _peak_theme(db, conds, date, taxonomy, name_by_id)}


def _rep_extreme(series, date, db, conds, taxonomy, name_by_id) -> dict:
    val = next((p["value"] for p in series if p["date"] == date), 0.0)
    return {"date": date, "driver": "positive" if val >= 0 else "negative",
            "theme": _peak_theme(db, conds, date, taxonomy, name_by_id)}
```
Aggiorna `_EMPTY_REP` (sostituisci `"peak": None` con `"extremes": None`):
```python
_EMPTY_REP = {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None, "extremes": None}
```
Nel ramo `total == 0`, nel dict `visibility` sostituisci `"peak": None` con `"extremes": None`.
**Sostituisci** il blocco finale `peak` (onda ④, da `insufficient = ...` fino al `return`) con:
```python
    insufficient = len(components) < 2
    if insufficient:
        vis["extremes"] = None
        rep["extremes"] = None
    else:
        taxonomy, name_by_id = _load_taxonomy(db, project_id)
        vmax, vmin = series_peak_date(vis["series"]), series_trough_date(vis["series"])
        vis["extremes"] = ({"max": _vis_extreme(components, weights, vmax, db, conds, taxonomy, name_by_id),
                            "min": _vis_extreme(components, weights, vmin, db, conds, taxonomy, name_by_id)}
                           if vmax and vmin else None)
        rmax, rmin = series_peak_date(rep["series"]), series_trough_date(rep["series"])
        rep["extremes"] = ({"max": _rep_extreme(rep["series"], rmax, db, conds, taxonomy, name_by_id),
                            "min": _rep_extreme(rep["series"], rmin, db, conds, taxonomy, name_by_id)}
                           if rmax and rmin else None)
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": insufficient}
```

- [ ] **Step 6: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py tests/test_analytics_indices_api.py -v`
Expected: PASS.
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 7: Commit**

```bash
git add backend/app/metrics/indices.py backend/app/metrics/sql_indices.py backend/tests/test_index_peaks.py backend/tests/test_analytics_indices_api.py
git commit -m "feat(indici): extremes{max,min} con tema/fattore (sostituisce peak singolo)"
```

---

### Task 2: Backend — summary: weekly_extremes + sentiment_extremes (`sql_summary`)

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_sql_summary.py` (o un nuovo `backend/tests/test_dashboard_extremes.py`)

**Interfaces:**
- Consumes: `_peak_week_rows`, `_top_theme`, `ProjectThemes` (esistenti).
- Produces: `_load_taxonomy(db, project_id) -> (taxonomy, name_by_id)`; `weekly_extremes` e `sentiment_extremes` nel dict di `sql_summary`.

- [ ] **Step 1: Write the failing test**

`backend/tests/test_dashboard_extremes.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.metrics.sql_summary import sql_summary
from app.metrics.indices import DEFAULT_INDEX_CONFIG
from app.models import Mention, Project, ProjectThemes


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        # settimana A (volume alto, molti positivi) vs settimana B (volume basso, molti negativi)
        rows = []
        for _ in range(6):
            rows.append(Mention(project_id=p.id, channel="x", text="eni bene", sentiment=1.0,
                                published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)))   # lun settimana A
        for _ in range(2):
            rows.append(Mention(project_id=p.id, channel="x", text="protesta eni", sentiment=-1.0,
                                published_at=datetime(2026, 5, 11, tzinfo=timezone.utc)))  # lun settimana B
        s.add_all(rows); s.commit()
        return p.id


def test_weekly_and_sentiment_extremes(db_engine):
    pid = _seed(db_engine)
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        out = sql_summary(s, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    we = out["weekly_extremes"]
    assert we["max"]["volume"] == 6 and we["min"]["volume"] == 2
    assert we["max"]["theme"] == "Energia"  # 'eni' → tassonomia
    se = out["sentiment_extremes"]
    assert se["positive"]["count"] == 6 and se["negative"]["count"] == 2
    assert "week_start" in se["positive"] and se["positive"]["theme"] == "Energia"


def test_extremes_null_when_empty(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="E"); s.add(p); s.commit(); pid = p.id
        out = sql_summary(s, pid, None, None, None, DEFAULT_INDEX_CONFIG)
    assert out["weekly_extremes"] is None and out["sentiment_extremes"] is None
```

- [ ] **Step 2: Run it (fails)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dashboard_extremes.py -v`
Expected: FAIL — `KeyError: 'weekly_extremes'`.

- [ ] **Step 3: Edit `sql_summary.py`**

Assicurati che gli import in cima includano `from datetime import date, time, timedelta, timezone` (aggiungi `timedelta` se manca) e `from app.models import Mention, ProjectThemes` (aggiungi `ProjectThemes` se manca).
Aggiungi un helper per la tassonomia e refactor `_enrich_peaks_with_theme` per usarlo (non-osservabile). Sopra `_enrich_peaks_with_theme`:
```python
def _load_taxonomy(db: Session, project_id: int):
    tax_row = (
        db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first()
    )
    taxonomy = tax_row.themes if tax_row else None
    name_by_id = {t["id"]: t.get("name", t["id"]) for t in (taxonomy or [])}
    return taxonomy, name_by_id


def _week_end(week_start: str) -> str:
    return (date.fromisoformat(week_start) + timedelta(days=6)).isoformat()


def _weekly_extremes(db: Session, conds: list, weekly_trend: list[dict], taxonomy, name_by_id) -> dict | None:
    if not weekly_trend:
        return None
    def block(w: dict) -> dict:
        theme = _top_theme(_peak_week_rows(db, conds, w["week_start"], _week_end(w["week_start"])), taxonomy, name_by_id)
        return {"week_start": w["week_start"], "volume": w["volume"], "theme": theme}
    mx = max(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    mn = min(weekly_trend, key=lambda w: (w["volume"], w["week_start"]))
    return {"max": block(mx), "min": block(mn)}


def _sentiment_extremes(db: Session, conds: list, sot: list[dict], taxonomy, name_by_id) -> dict | None:
    if not sot:
        return None
    def block(w: dict, key: str) -> dict:
        theme = _top_theme(_peak_week_rows(db, conds, w["week_start"], _week_end(w["week_start"])), taxonomy, name_by_id)
        return {"week_start": w["week_start"], "count": w[key], "theme": theme}
    pos = max(sot, key=lambda w: (w["positive"], w["week_start"]))
    neg = max(sot, key=lambda w: (w["negative"], w["week_start"]))
    return {"positive": block(pos, "positive"), "negative": block(neg, "negative")}
```
In `_enrich_peaks_with_theme`, **sostituisci** il caricamento inline della tassonomia con `taxonomy, name_by_id = _load_taxonomy(db, project_id)` (rimuovi le righe `tax_row = …`/`taxonomy = …`/`name_by_id = …`).
In `sql_summary(...)`, dopo `peaks = _enrich_peaks_with_theme(...)`, carica una volta la tassonomia e calcola i due campi; poi aggiungili a `out`:
```python
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    ...
    out = {
        ...
        "conversation_types": conversation_types(db, conds),
        "weekly_extremes": _weekly_extremes(db, conds, temp["weekly_trend"], taxonomy, name_by_id),
        "sentiment_extremes": _sentiment_extremes(db, conds, temp["sentiment_over_time"], taxonomy, name_by_id),
    }
```

- [ ] **Step 4: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_dashboard_extremes.py tests/test_sql_summary.py -v`
Expected: PASS.
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/tests/test_dashboard_extremes.py
git commit -m "feat(dashboard): weekly_extremes + sentiment_extremes con tema nel summary"
```

---

### Task 3: Frontend — tipi + helper indexPeak + fixture

**Files:**
- Modify: `frontend/src/api.ts`, `frontend/src/api.test.ts`, `frontend/src/lib/indexPeak.ts`

**Interfaces:**
- Produces: `IndexExtreme`, `IndexExtremes`, `WeeklyExtreme`, `SentimentExtreme`; `indexExtremeTip(extreme, kind)`; `IndicesResult.{visibility,reputational_impact}.extremes`; `AnalyticsSummary.{weekly_extremes,sentiment_extremes}`.

- [ ] **Step 1: Update `api.ts` types**

Sostituisci `IndexPeak` e il blocco `IndicesResult` (righe ~174-178) con:
```typescript
export interface IndexExtreme { date: string; driver: string; theme: string | null }
export interface IndexExtremes { max: IndexExtreme; min: IndexExtreme }
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string; delta: number | null; extremes: IndexExtremes | null };
  reputational_impact: { value: number; series: SeriesPoint[]; coverage: number; fallbacks: string[]; delta: number | null; extremes: IndexExtremes | null };
  insufficient_data: boolean;
}
```
Aggiungi i tipi degli estremi settimanali (vicino a `WeeklyPoint`/`SentimentWeekPoint`):
```typescript
export interface WeeklyExtreme { week_start: string; volume: number; theme: string | null }
export interface WeeklyExtremes { max: WeeklyExtreme; min: WeeklyExtreme }
export interface SentimentExtreme { week_start: string; count: number; theme: string | null }
export interface SentimentExtremes { positive: SentimentExtreme; negative: SentimentExtreme }
```
In `AnalyticsSummary`, aggiungi i due campi dopo `conversation_types`:
```typescript
  weekly_extremes: WeeklyExtremes | null;
  sentiment_extremes: SentimentExtremes | null;
```

- [ ] **Step 2: Fix the `IndicesResult` fixture in `api.test.ts`**

Nel test `getIndices …` (il `const fake: IndicesResult = {…}`), sostituisci `peak: null` con `extremes: null` su **entrambi** gli indici:
```typescript
    visibility: { value: 50, series: [], weights: {}, basis: "x", delta: null, extremes: null },
    reputational_impact: { value: 0, series: [], coverage: 1, fallbacks: [], delta: null, extremes: null },
```

- [ ] **Step 3: Adapt `lib/indexPeak.ts`**

Sostituisci il contenuto con (rinomina `IndexPeak`→`IndexExtreme`, mantieni `indexPeakCaption`, aggiungi `indexExtremeTip`):
```typescript
import { IndexExtreme } from "@/api";

const VIS_DRIVER: Record<string, string> = {
  reach: "reach", volume: "volume", audience: "audience", amplification: "condivisioni",
};
const REP_DRIVER: Record<string, string> = {
  positive: "sentiment positivo", negative: "sentiment negativo",
};

function ddmm(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

function driverLabel(extreme: IndexExtreme, kind: "visibility" | "reputational"): string {
  const map = kind === "visibility" ? VIS_DRIVER : REP_DRIVER;
  return map[extreme.driver] ?? extreme.driver;
}

export function indexPeakCaption(extreme: IndexExtreme | null | undefined, kind: "visibility" | "reputational"): string | null {
  if (!extreme) return null;
  const when = ddmm(extreme.date);
  const theme = extreme.theme ? ` · ${extreme.theme}` : "";
  if (kind === "visibility") return `Picco ${when} · trainato da ${driverLabel(extreme, kind)}${theme}`;
  return `Giorno critico ${when} · ${driverLabel(extreme, kind)}${theme}`;
}

export function indexExtremeTip(extreme: IndexExtreme, kind: "visibility" | "reputational"): string {
  const theme = extreme.theme ? ` · ${extreme.theme}` : "";
  const prefix = kind === "visibility" ? `trainato da ${driverLabel(extreme, kind)}` : driverLabel(extreme, kind);
  return `${prefix}${theme}`;
}
```

- [ ] **Step 4: Update the indexPeak test**

In `frontend/src/lib/indexPeak.test.ts`, aggiorna le chiamate (il tipo passato è ora `IndexExtreme`, stessa forma `{date,driver,theme}`) e aggiungi un caso per `indexExtremeTip`:
```typescript
import { indexExtremeTip, indexPeakCaption } from "./indexPeak";

test("caption visibility", () => {
  expect(indexPeakCaption({ date: "2026-05-01", driver: "reach", theme: "Energia" }, "visibility"))
    .toBe("Picco 01/05 · trainato da reach · Energia");
});
test("caption reputational", () => {
  expect(indexPeakCaption({ date: "2026-03-09", driver: "negative", theme: null }, "reputational"))
    .toBe("Giorno critico 09/03 · sentiment negativo");
});
test("caption null", () => { expect(indexPeakCaption(null, "visibility")).toBeNull(); });
test("tip visibility amplification", () => {
  expect(indexExtremeTip({ date: "2026-05-02", driver: "amplification", theme: "X" }, "visibility"))
    .toBe("trainato da condivisioni · X");
});
test("tip reputational no theme", () => {
  expect(indexExtremeTip({ date: "2026-05-02", driver: "positive", theme: null }, "reputational"))
    .toBe("sentiment positivo");
});
```

- [ ] **Step 5: Run + build**

Run: `cd frontend && npx vitest run src/lib/indexPeak.test.ts && npm run build`
Expected: PASS; build pulita.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/lib/indexPeak.ts frontend/src/lib/indexPeak.test.ts
git commit -m "feat(dashboard): tipi extremes + helper indexExtremeTip"
```

---

### Task 4: Frontend — IndexCard: tooltip max/min + caption da extremes

**Files:**
- Modify: `frontend/src/components/dashboard/IndexCard.tsx`, `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `IndexExtremes`, `indexPeakCaption`, `indexExtremeTip` (Task 3).

- [ ] **Step 1: Rewrite `IndexCard.tsx`**

```tsx
import { Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { IndexExtremes, SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";
import { minMax } from "@/lib/extrema";
import { indexExtremeTip, indexPeakCaption } from "@/lib/indexPeak";

const TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos", down: "bg-neg/15 text-neg", flat: "bg-muted text-muted-foreground",
};

export function IndexCard({
  title, value, series, subtitle, footnotes, delta, extremes, kind,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
  delta?: number | null; extremes?: IndexExtremes | null; kind: "visibility" | "reputational";
}) {
  const d = deltaLabel(delta ?? null);
  const ext = minMax(series, "value", "date");
  const tipByDate = new Map<string, string>();
  if (extremes) {
    tipByDate.set(extremes.max.date, indexExtremeTip(extremes.max, kind));
    tipByDate.set(extremes.min.date, indexExtremeTip(extremes.min, kind));
  }
  const caption = indexPeakCaption(extremes ? (kind === "visibility" ? extremes.max : extremes.min) : null, kind);
  const renderTip = ({ active, label, payload }: { active?: boolean; label?: string; payload?: { value: number }[] }) => {
    if (!active || !payload?.length) return null;
    const tip = label ? tipByDate.get(String(label)) : undefined;
    return (
      <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
        <div className="font-medium">{String(label)} · {payload[0].value}</div>
        {tip && <div className="text-muted-foreground">{tip}</div>}
      </div>
    );
  };
  return (
    <Card>
      <CardContent className="p-5">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
        <div className="mt-1 flex items-center gap-2">
          <div className="text-3xl font-bold tracking-tight">{value.toFixed(1)}</div>
          {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONE[d.tone]}`} title="vs periodo precedente">{d.text}</span>}
        </div>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        <div className="mt-3 h-32">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ left: 4, right: 8, top: 4 }}>
              <XAxis dataKey="date" fontSize={10} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" minTickGap={24} />
              <Tooltip content={renderTip} />
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
              {ext.max && <ReferenceDot x={ext.max.label} y={ext.max.value} r={4} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5} />}
              {ext.min && <ReferenceDot x={ext.min.label} y={ext.min.value} r={4} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5} />}
            </LineChart>
          </ResponsiveContainer>
        </div>
        {caption && <p className="mt-1 text-xs text-muted-foreground">{caption}</p>}
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-600">{f}</p>)}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Update `Dashboard.tsx`**

Nelle due `IndexCard`, sostituisci `peak=… peakKind=…` con `extremes=… kind=…`:
```tsx
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} extremes={indices.visibility.extremes} kind="visibility" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta}
              extremes={indices.reputational_impact.extremes} kind="reputational" />
```

- [ ] **Step 3: Build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde; build pulita.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/dashboard/IndexCard.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(dashboard): tooltip tema/fattore su max/min degli indici"
```

---

### Task 5: Frontend — VolumePeaks: tooltip max/min + fallback ai punti notevoli

**Files:**
- Modify: `frontend/src/components/dashboard/VolumePeaks.tsx`, `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `WeeklyExtremes` (Task 3).

- [ ] **Step 1: Edit `VolumePeaks.tsx`**

Aggiungi `WeeklyExtremes` all'import `@/api` e una prop `extremes`. Firma:
```tsx
import { Peak, WeeklyExtremes, WeeklyPoint } from "@/api";
...
export function VolumePeaks({ data, peaks, extremes }: { data: WeeklyPoint[]; peaks: Peak[]; extremes: WeeklyExtremes | null }) {
```
Sostituisci il `<Tooltip contentStyle=… />` (riga 26) con un tooltip custom che mostra il tema sui max/min:
```tsx
              <Tooltip content={({ active, label, payload }: { active?: boolean; label?: string; payload?: { value: number }[] }) => {
                if (!active || !payload?.length) return null;
                const ws = String(label);
                const theme = extremes && ws === extremes.max.week_start ? extremes.max.theme
                  : extremes && ws === extremes.min.week_start ? extremes.min.theme : null;
                return (
                  <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                    <div className="font-medium">{ws} · {payload[0].value}</div>
                    {theme && <div className="text-muted-foreground">Tema: {theme}</div>}
                  </div>
                );
              }} />
```
Nel pannello a destra, sostituisci la riga `{peaks.length === 0 && <p>Nessun picco…</p>}` con il fallback ai punti notevoli:
```tsx
            {peaks.length === 0 && extremes && (
              <>
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs font-medium text-pos">▲ Max {extremes.max.week_start} · {extremes.max.volume.toLocaleString("it-IT")}</div>
                  {extremes.max.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.max.theme}</span></div>}
                </div>
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs font-medium text-neg">▼ Min {extremes.min.week_start} · {extremes.min.volume.toLocaleString("it-IT")}</div>
                  {extremes.min.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.min.theme}</span></div>}
                </div>
              </>
            )}
            {peaks.length === 0 && !extremes && <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>}
```

- [ ] **Step 2: Pass `extremes` from `Dashboard.tsx`**

Riga ~104: `<VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} />` → diventa:
```tsx
      <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} />
```

- [ ] **Step 3: Build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: build pulita.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/dashboard/VolumePeaks.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(dashboard): tooltip tema + fallback punti notevoli nel Volume"
```

---

### Task 6: Frontend — SentimentOverTime marker + ConversationTypes %

**Files:**
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`, `frontend/src/components/dashboard/ConversationTypes.tsx`, `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `SentimentExtremes` (Task 3).

- [ ] **Step 1: Edit `SentimentOverTime.tsx`**

Aggiungi `ReferenceDot` agli import recharts e `SentimentExtremes` da `@/api`; prop `extremes`:
```tsx
import { Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SentimentExtremes, SentimentWeekPoint } from "@/api";
...
export function SentimentOverTime({ data, extremes }: { data: SentimentWeekPoint[]; extremes: SentimentExtremes | null }) {
```
Sostituisci il `<Tooltip contentStyle=… />` con un tooltip custom che mostra il tema sui due picchi, e aggiungi i due `ReferenceDot` dopo le `<Line>`:
```tsx
            <Tooltip content={({ active, label, payload }: { active?: boolean; label?: string; payload?: { value: number; name?: string; color?: string }[] }) => {
              if (!active || !payload?.length) return null;
              const ws = String(label);
              const theme = extremes && ws === extremes.positive.week_start ? extremes.positive.theme
                : extremes && ws === extremes.negative.week_start ? extremes.negative.theme : null;
              return (
                <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                  <div className="font-medium">{ws}</div>
                  {payload.map((p) => <div key={p.name} style={{ color: p.color }}>{p.name}: {p.value}</div>)}
                  {theme && <div className="mt-0.5 text-muted-foreground">Tema: {theme}</div>}
                </div>
              );
            }} />
            <Line type="monotone" dataKey="positive" stroke="hsl(var(--pos))" strokeWidth={2} dot={false} name="Positivi" />
            <Line type="monotone" dataKey="neutral" stroke="hsl(var(--neu))" strokeWidth={2} dot={false} name="Neutri" />
            <Line type="monotone" dataKey="negative" stroke="hsl(var(--neg))" strokeWidth={2} dot={false} name="Negativi" />
            {extremes && <ReferenceDot x={extremes.positive.week_start} y={extremes.positive.count} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5} />}
            {extremes && <ReferenceDot x={extremes.negative.week_start} y={extremes.negative.count} r={5} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5} />}
```
(Rimuovi le tre vecchie righe `<Line>` duplicate se le riscrivi qui sopra — devono restare una sola volta.)

- [ ] **Step 2: Edit `ConversationTypes.tsx`** — aggiungi le % sotto la mini-barra. Dopo il `<div className="ml-32 flex h-1.5 …">…barra…</div>`, aggiungi:
```tsx
                <div className="ml-32 text-[11px]">
                  <span className="font-medium text-pos">{Math.round((d.sentiment.pos / tot) * 100)}% pos</span>
                  <span className="text-muted-foreground"> · {Math.round((d.sentiment.neu / tot) * 100)}% neu · </span>
                  <span className="font-medium text-neg">{Math.round((d.sentiment.neg / tot) * 100)}% neg</span>
                </div>
```
(`tot` è già calcolato nella callback, riga 14.)

- [ ] **Step 3: Pass `extremes` to `SentimentOverTime` in `Dashboard.tsx`**

Riga ~107: `<SentimentOverTime data={summary.sentiment_over_time} />` → diventa:
```tsx
        <SentimentOverTime data={summary.sentiment_over_time} extremes={summary.sentiment_extremes} />
```

- [ ] **Step 4: Build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde; build pulita.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/dashboard/SentimentOverTime.tsx frontend/src/components/dashboard/ConversationTypes.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(dashboard): marker picco pos/neg nel sentiment + % nei tipi di conversazione"
```

---

### Task 7 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npx vitest run && npm run build` → all pass; build pulita.

---

### Task 8 (verifica e2e, manuale — Docker su)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica: `docker compose -f docker-compose.yml -f <override-alt> up -d --build backend` (porte alt 8002/5434); dev frontend :5200 ricarica da solo.
- [ ] **Step 2: API** — `curl -s "http://localhost:8002/projects/9/analytics/indices" | python3 -c "import sys,json;d=json.load(sys.stdin);print('VIS',d['visibility']['extremes']);print('REP',d['reputational_impact']['extremes'])"` → max/min con tema; `curl -s "http://localhost:8002/projects/9/analytics/summary" | python3 -c "import sys,json;d=json.load(sys.stdin);print('WK',d['weekly_extremes']);print('SE',d['sentiment_extremes'])"`. **Tempo** del summary annotato (deve restare nei pochi secondi).
- [ ] **Step 3: Browser** (project 9) → Dashboard: hover sui marker max/min di Indici e Volume mostra il tema; il pannello Volume mostra i punti notevoli (Max/Min · tema) quando non ci sono picchi k-sigma; Sentiment nel tempo mostra i due marker (picco pos/neg) con tema su hover; Tipo di conversazione mostra le %. Screenshot.

---

## Self-Review (compilata)

**Spec coverage:** §2 indici extremes (T1 backend, T4 frontend) ✓; §3 volume weekly_extremes + fallback (T2 backend, T5 frontend) ✓; §4 sentiment_extremes + marker (T2 backend, T6 frontend) ✓; §5 % tipi (T6) ✓; §6 helper puri `series_trough_date`/`_weekly_extremes`/`_sentiment_extremes` + riuso `_top_theme`/`_peak_week_rows` ✓; §7 test backend/frontend/e2e (T1/T2/T7/T8) ✓.

**Placeholder scan:** nessun TBD; codice completo. (Nei passi "Pass extremes from Dashboard" il nome della variabile summary va preso dal file — è `<summary>.weekly_extremes`/`.sentiment_extremes`; la variabile esiste già lì come fonte di `data`/`peaks`.)

**Type consistency:** `extremes:{max,min}` con `{date,driver,theme}` identico tra backend (T1), `IndexExtreme`/`IndexExtremes` (T3) e `IndexCard` (T4). `weekly_extremes`/`sentiment_extremes` shape backend (T2) = `WeeklyExtremes`/`SentimentExtremes` (T3) = consumo in VolumePeaks (T5)/SentimentOverTime (T6). `indexPeakCaption`/`indexExtremeTip` firme (T3) usate in T4. `series_trough_date` (T1) speculare a `series_peak_date`. Rimozione `series_extreme_date` allineata (T1).

**Nota perf:** T2 aggiunge 4 lookup-tema settimanali al summary (riuso `_peak_week_rows`); ordine simile ai temi dei picchi k-sigma già presenti — verifica tempo in T8.

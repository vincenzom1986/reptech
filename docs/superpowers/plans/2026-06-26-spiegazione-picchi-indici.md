# Spiegazione picchi indici (onda ④) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ogni card indice (Visibilità / Impatto) mostra una caption che spiega il suo picco: il fattore strutturale che l'ha trainato + il tema dominante di quel giorno.

**Architecture:** Backend: funzioni PURE in `indices.py` (selezione del punto da spiegare + componente trainante della Visibilità, riusando la stessa `normalize_series` dell'indice → parità) + assemblaggio in `sql_indices` di un campo `peak` per indice (tema via `_top_theme` sulle mention del giorno di picco, riusando `_peak_week_rows` con start==end). Frontend: helper puro `lib/indexPeak` per la caption + prop `peak` su `IndexCard`.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, React + TS + Tailwind, Recharts, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH). Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict + vite, pulita).
- **`peak` additivo e retro-compatibile** su `GET /analytics/indices`; `null` quando `insufficient_data` (serie < 2 giorni) o serie vuota.
- **Visibilità:** punto = data del **massimo** della serie (tie → data più recente); driver = **argmax** dei contributi `peso[k]·normalizzato[k]` sui 4 componenti (`reach/volume/audience/amplification`), **riusando `normalize_series` di `visibility_index`** (parità). Tie driver → ordine `(reach, volume, audience, amplification)`.
- **Impatto:** punto = data con **massima deviazione assoluta dalla media** della serie (tie → valore più basso); driver = `"positive"` se `value≥0` altrimenti `"negative"`.
- **Tema** del giorno di picco: riusa `_top_theme(_peak_week_rows(db, conds, day, day), taxonomy, name_by_id)` (finestra 1 giorno UTC; tassonomia → tema più frequente, fallback word-cloud keyword). Rispetta i filtri `from/to/channel` (già in `conds`).
- Output `peak`: `{date: "YYYY-MM-DD", driver: str, theme: str|null}`. Funzioni pure esistenti INTATTE. Nessuna migrazione, nessuna dipendenza nuova.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Backend — funzioni pure (selezione punto + driver Visibilità)

**Files:**
- Modify: `backend/app/metrics/indices.py`
- Test: `backend/tests/test_index_peaks.py`

**Interfaces:**
- Consumes: `normalize_series`, `_VIS_COMPONENTS` (già in `indices.py`).
- Produces:
  - `series_peak_date(series: list[dict]) -> str | None`
  - `series_extreme_date(series: list[dict]) -> str | None`
  - `visibility_peak_driver(daily_components: list[dict], weights: dict, peak_date: str) -> str | None`

- [ ] **Step 1: Write the failing test**

`backend/tests/test_index_peaks.py`:
```python
from app.metrics.indices import series_extreme_date, series_peak_date, visibility_peak_driver

WEIGHTS = {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15}

# Su 2 giorni: d1 ha reach altissimo e gli altri componenti bassi; d2 il contrario.
COMPS = [
    {"date": "2026-05-01", "reach": 100.0, "volume": 1.0, "audience": 1.0, "amplification": 1.0},
    {"date": "2026-05-02", "reach": 1.0, "volume": 100.0, "audience": 100.0, "amplification": 100.0},
]


def test_series_peak_date_max_tie_latest():
    s = [{"date": "2026-05-01", "value": 5.0}, {"date": "2026-05-03", "value": 9.0}, {"date": "2026-05-02", "value": 9.0}]
    assert series_peak_date(s) == "2026-05-03"  # tie 9.0 → data più recente
    assert series_peak_date([]) is None


def test_series_extreme_date_absdev_tie_min():
    # media = 0; +10 e -10 stesso scarto → tie → il più basso (-10)
    s = [{"date": "2026-05-01", "value": 10.0}, {"date": "2026-05-02", "value": -10.0}, {"date": "2026-05-03", "value": 0.0}]
    assert series_extreme_date(s) == "2026-05-02"
    assert series_extreme_date([]) is None


def test_visibility_peak_driver_argmax_and_weights():
    # d1: reach normalizzato 1.0, altri 0.0 → con pesi default vince reach
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-01") == "reach"
    # con peso tutto su volume, su d2 (volume normalizzato 1.0) vince volume
    assert visibility_peak_driver(COMPS, {"reach": 0.0, "volume": 1.0, "audience": 0.0, "amplification": 0.0}, "2026-05-02") == "volume"
    assert visibility_peak_driver(COMPS, WEIGHTS, "2026-05-09") is None  # data assente
    assert visibility_peak_driver([], WEIGHTS, "2026-05-01") is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py -v`
Expected: FAIL — `ImportError: cannot import name 'series_extreme_date'`.

- [ ] **Step 3: Implement the three pure helpers**

In fondo a `backend/app/metrics/indices.py`:
```python
def series_peak_date(series: list[dict]) -> str | None:
    """Data del valore massimo nella serie; in caso di parità, la data più recente."""
    if not series:
        return None
    return max(series, key=lambda p: (p["value"], p["date"]))["date"]


def series_extreme_date(series: list[dict]) -> str | None:
    """Data che massimizza lo scarto assoluto dalla media; in caso di parità, il valore più basso."""
    if not series:
        return None
    mean = sum(p["value"] for p in series) / len(series)
    return max(series, key=lambda p: (abs(p["value"] - mean), -p["value"]))["date"]


def visibility_peak_driver(daily_components: list[dict], weights: dict, peak_date: str) -> str | None:
    """Componente che contribuisce di più al punteggio di Visibilità nel giorno `peak_date`
    (argmax di peso × valore-normalizzato; stessa `normalize_series` di visibility_index → parità)."""
    if not daily_components:
        return None
    idx = next((i for i, d in enumerate(daily_components) if d["date"] == peak_date), None)
    if idx is None:
        return None
    normalized = {
        key: normalize_series([float(d.get(key) or 0.0) for d in daily_components])
        for key in _VIS_COMPONENTS
    }
    contributions = {k: float(weights.get(k, 0.0)) * normalized[k][idx] for k in _VIS_COMPONENTS}
    return max(_VIS_COMPONENTS, key=lambda k: contributions[k])  # tie → ordine _VIS_COMPONENTS
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py -v`
Expected: PASS (3 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/indices.py backend/tests/test_index_peaks.py
git commit -m "feat(indici): funzioni pure selezione picco + componente trainante Visibilità"
```

---

### Task 2: Backend — campo `peak` in `sql_indices` (driver + tema)

**Files:**
- Modify: `backend/app/metrics/sql_indices.py`
- Test: `backend/tests/test_index_peaks.py` (aggiunge test endpoint)

**Interfaces:**
- Consumes: `series_peak_date`, `series_extreme_date`, `visibility_peak_driver` (Task 1); `_top_theme`, `_peak_week_rows` (`sql_summary.py`); `ProjectThemes` (`app.models`).
- Produces: ogni indice nel dict di ritorno di `sql_indices` ha `"peak": {date, driver, theme} | None`.

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_index_peaks.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project, ProjectThemes


def _seed_two_days(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        s.add_all([
            # d1: reach altissimo → picco Visibilità; sentiment positivo; testo che matcha 'eni'
            Mention(project_id=p.id, channel="x", text="eni sale in borsa", sentiment=0.5, reach=1000,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            # d2: reach basso; sentiment molto negativo → estremo reputazionale; testo senza 'eni'
            Mention(project_id=p.id, channel="x", text="protesta", sentiment=-1.0, reach=1,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_indices_peak_visibility_and_reputational(client, db_engine):
    pid = _seed_two_days(db_engine)
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["visibility"]["peak"] == {"date": "2026-05-01", "driver": "reach", "theme": "Energia"}
    rep = body["reputational_impact"]["peak"]
    assert rep["date"] == "2026-05-02" and rep["driver"] == "negative"
    assert rep["theme"] == "protesta"  # nessun match tassonomia → keyword word-cloud


def test_indices_peak_null_when_insufficient(client, db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="One"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, channel="x", text="eni", sentiment=1.0, reach=10,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/indices").json()
    assert body["insufficient_data"] is True
    assert body["visibility"]["peak"] is None
    assert body["reputational_impact"]["peak"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py -v`
Expected: FAIL — `KeyError: 'peak'` (campo non ancora presente).

- [ ] **Step 3: Add the `peak` assembly**

In `backend/app/metrics/sql_indices.py`, estendi gli import in cima (NON duplicare quelli già presenti):
```python
from app.metrics.indices import series_extreme_date, series_peak_date, visibility_index, visibility_peak_driver
from app.metrics.sql_summary import _peak_week_rows, _summary_where, _top_theme, _utc_day_expr
from app.models import Mention, ProjectThemes
```
Subito dopo gli import (prima di `visibility_components`), aggiungi due helper:
```python
def _load_taxonomy(db: Session, project_id: int):
    tax_row = (
        db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first()
    )
    taxonomy = tax_row.themes if tax_row else None
    name_by_id = {t["id"]: t.get("name", t["id"]) for t in (taxonomy or [])}
    return taxonomy, name_by_id


def _peak_theme(db: Session, conds: list, day: str, taxonomy, name_by_id) -> str | None:
    return _top_theme(_peak_week_rows(db, conds, day, day), taxonomy, name_by_id)  # finestra 1 giorno UTC
```
Aggiorna `_EMPTY_REP` per includere `peak`:
```python
_EMPTY_REP = {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None, "peak": None}
```
Nel ramo `total == 0` di `sql_indices`, aggiungi `"peak": None` al dict `visibility`:
```python
            "visibility": {"value": 0.0, "series": [], "weights": weights,
                           "basis": "min-max giornaliero nel periodo", "delta": None, "peak": None},
```
Infine, SOSTITUISCI la riga finale `return {"visibility": vis, "reputational_impact": rep, "insufficient_data": len(components) < 2}` con:
```python
    insufficient = len(components) < 2
    if insufficient:
        vis["peak"] = None
        rep["peak"] = None
    else:
        taxonomy, name_by_id = _load_taxonomy(db, project_id)
        vis_date = series_peak_date(vis["series"])
        vis["peak"] = (
            {"date": vis_date,
             "driver": visibility_peak_driver(components, weights, vis_date),
             "theme": _peak_theme(db, conds, vis_date, taxonomy, name_by_id)}
            if vis_date else None
        )
        rep_date = series_extreme_date(rep["series"])
        if rep_date:
            rep_val = next((p["value"] for p in rep["series"] if p["date"] == rep_date), 0.0)
            rep["peak"] = {"date": rep_date,
                           "driver": "positive" if rep_val >= 0 else "negative",
                           "theme": _peak_theme(db, conds, rep_date, taxonomy, name_by_id)}
        else:
            rep["peak"] = None
    return {"visibility": vis, "reputational_impact": rep, "insufficient_data": insufficient}
```
NB: `_peak_week_rows(db, conds, day, day)` copre esattamente il giorno UTC `[day 00:00, day 23:59:59.999999]`. Nessun ciclo di import (sql_summary non importa sql_indices).

- [ ] **Step 4: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_index_peaks.py -v`
Expected: PASS (3 puri + 2 endpoint).
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/sql_indices.py backend/tests/test_index_peaks.py
git commit -m "feat(indici): campo peak (driver + tema del giorno) in /analytics/indices"
```

---

### Task 3: Frontend — tipi `IndexPeak` + helper caption `lib/indexPeak`

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/api.test.ts` (il fixture `IndicesResult` deve includere il nuovo `peak`)
- Create: `frontend/src/lib/indexPeak.ts`
- Test: `frontend/src/lib/indexPeak.test.ts`

**Interfaces:**
- Consumes: niente (helper puro).
- Produces: `IndexPeak { date; driver; theme }`; `IndicesResult.{visibility,reputational_impact}.peak`; `indexPeakCaption(peak, kind) -> string | null`.

- [ ] **Step 1: Write the failing test**

`frontend/src/lib/indexPeak.test.ts`:
```typescript
import { indexPeakCaption } from "./indexPeak";

test("visibility caption: driver tradotto + tema", () => {
  expect(indexPeakCaption({ date: "2026-05-01", driver: "reach", theme: "Energia" }, "visibility"))
    .toBe("Picco 01/05 · trainato da reach · Energia");
});

test("visibility caption: amplification → condivisioni, senza tema", () => {
  expect(indexPeakCaption({ date: "2026-05-02", driver: "amplification", theme: null }, "visibility"))
    .toBe("Picco 02/05 · trainato da condivisioni");
});

test("reputational caption: driver tradotto", () => {
  expect(indexPeakCaption({ date: "2026-03-09", driver: "negative", theme: null }, "reputational"))
    .toBe("Giorno critico 09/03 · sentiment negativo");
});

test("peak null → caption null", () => {
  expect(indexPeakCaption(null, "visibility")).toBeNull();
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/lib/indexPeak.test.ts`
Expected: FAIL — modulo `./indexPeak` inesistente.

- [ ] **Step 3: Add types in `api.ts` + create `lib/indexPeak.ts`**

In `frontend/src/api.ts`, sostituisci il blocco `SeriesPoint`/`IndicesResult` (righe 173-178) con:
```typescript
export interface SeriesPoint { date: string; value: number }
export interface IndexPeak { date: string; driver: string; theme: string | null }
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string; delta: number | null; peak: IndexPeak | null };
  reputational_impact: { value: number; series: SeriesPoint[]; coverage: number; fallbacks: string[]; delta: number | null; peak: IndexPeak | null };
  insufficient_data: boolean;
}
```
In `frontend/src/api.test.ts`, il fixture `const fake: IndicesResult` (righe 30-34) ora non compila perché manca `peak`. Aggiorna le due righe `visibility`/`reputational_impact` aggiungendo `peak: null`:
```typescript
  const fake: IndicesResult = {
    visibility: { value: 50, series: [], weights: {}, basis: "x", delta: null, peak: null },
    reputational_impact: { value: 0, series: [], coverage: 1, fallbacks: [], delta: null, peak: null },
    insufficient_data: false,
  };
```
Crea `frontend/src/lib/indexPeak.ts`:
```typescript
import { IndexPeak } from "@/api";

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

export function indexPeakCaption(peak: IndexPeak | null | undefined, kind: "visibility" | "reputational"): string | null {
  if (!peak) return null;
  const when = ddmm(peak.date);
  const theme = peak.theme ? ` · ${peak.theme}` : "";
  if (kind === "visibility") {
    return `Picco ${when} · trainato da ${VIS_DRIVER[peak.driver] ?? peak.driver}${theme}`;
  }
  return `Giorno critico ${when} · ${REP_DRIVER[peak.driver] ?? peak.driver}${theme}`;
}
```

- [ ] **Step 4: Run the test (passes) + build**

Run: `cd frontend && npx vitest run src/lib/indexPeak.test.ts`
Expected: PASS.
Run: `cd frontend && npm run build`
Expected: build pulita (tsc strict). `IndicesResult` ora richiede `peak`: l'unico literal era il fixture in `api.test.ts`, aggiornato qui sopra; i consumatori (Dashboard/IndexCard) leggono solo campi esistenti finché il Task 4 non aggiunge la prop.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/lib/indexPeak.ts frontend/src/lib/indexPeak.test.ts
git commit -m "feat(indici): tipi IndexPeak + helper caption indexPeakCaption"
```

---

### Task 4: Frontend — caption su `IndexCard` + wiring `Dashboard`

**Files:**
- Modify: `frontend/src/components/dashboard/IndexCard.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `indexPeakCaption` (Task 3); `IndexPeak`, `IndicesResult` (Task 3).
- Produces: caption del picco sotto il grafico di ogni `IndexCard`.

- [ ] **Step 1: `IndexCard` — prop `peak`/`peakKind` + caption**

In `frontend/src/components/dashboard/IndexCard.tsx`: aggiungi gli import e la prop, renderizza la caption sotto il grafico. Import:
```tsx
import { IndexPeak, SeriesPoint } from "@/api";
import { indexPeakCaption } from "@/lib/indexPeak";
```
(`SeriesPoint` è già importato — aggiungi solo `IndexPeak` alla stessa riga.)
Cambia la firma (aggiungi `peak`, `peakKind`):
```tsx
export function IndexCard({
  title, value, series, subtitle, footnotes, delta, peak, peakKind,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
  delta?: number | null; peak?: IndexPeak | null; peakKind: "visibility" | "reputational";
}) {
```
Subito dopo il `</div>` di chiusura del contenitore del grafico (la riga `</div>` dopo `</ResponsiveContainer>`), e prima del `footnotes?.map(...)`, inserisci:
```tsx
        {peak && <p className="mt-1 text-xs text-muted-foreground">{indexPeakCaption(peak, peakKind)}</p>}
```

- [ ] **Step 2: `Dashboard` — passa `peak` e `peakKind`**

In `frontend/src/components/dashboard/Dashboard.tsx`, nelle due `IndexCard` (righe ~90-97), aggiungi le prop:
```tsx
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} peak={indices.visibility.peak} peakKind="visibility" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta}
              peak={indices.reputational_impact.peak} peakKind="reputational" />
```

- [ ] **Step 3: Test + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. `indexPeak.test`); build pulita (tsc strict — `peakKind` è obbligatoria e fornita su entrambe le card).

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/dashboard/IndexCard.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(indici): caption spiegazione picco sotto ogni IndexCard"
```

---

### Task 5 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npx vitest run && npm run build` → all pass; build pulita.

---

### Task 6 (verifica e2e, manuale — Docker su)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica col codice nuovo: `docker compose -f docker-compose.yml -f <override-alt> up -d --build backend` (porte alt 8002/5434); il dev frontend :5200 ricarica da solo.
- [ ] **Step 2: API** — `curl -s "http://localhost:8002/projects/9/analytics/indices" | python3 -c "import sys,json;d=json.load(sys.stdin);print('VIS',d['visibility']['peak']);print('REP',d['reputational_impact']['peak'])"` → ogni `peak` ha `date`/`driver`/`theme` coerenti; con periodo <2 giorni (`?from=...&to=...` stesso giorno) → entrambi `null`.
- [ ] **Step 3: Browser** (project 9) → Dashboard → le due card indice mostrano la caption: Visibilità «Picco gg/mm · trainato da … · tema», Impatto «Giorno critico gg/mm · sentiment … · tema». Screenshot.

---

## Self-Review (compilata)

**Spec coverage:**
- §3 selezione punto (Visibilità max / Impatto max-dev) → `series_peak_date`/`series_extreme_date` (Task 1). ✓
- §4.1 driver Visibilità (argmax contributo, parità normalize) → `visibility_peak_driver` (Task 1). ✓
- §4.2 driver Impatto (segno del valore) → assemblaggio in `sql_indices` (Task 2). ✓
- §5 tema del giorno (riuso `_top_theme`+`_peak_week_rows` finestra 1 giorno) → `_peak_theme` (Task 2). ✓
- §6 endpoint `peak` additivo + `null` se insufficiente → Task 2 (l'endpoint `analytics_indices` ritorna già il dict di `sql_indices`, nessuna modifica all'endpoint). ✓
- §7 caption frontend (mappa driver IT, gg/mm, no caption se null) → `lib/indexPeak` (Task 3) + `IndexCard`/`Dashboard` (Task 4). ✓
- §8 test pure + endpoint + vitest caption + e2e → Task 1/2/3/5/6. ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `peak` = `{date, driver, theme}` identico tra backend (Task 2), tipo `IndexPeak` (Task 3) e prop `IndexCard` (Task 4); `indexPeakCaption(peak, kind)` con `kind: "visibility"|"reputational"` usato uniformemente (Task 3/4); `series_peak_date`/`series_extreme_date`/`visibility_peak_driver` definiti in Task 1 e consumati in Task 2 con le stesse firme. ✓

**Nota cicli import:** `sql_indices` importa `_top_theme`/`_peak_week_rows`/`ProjectThemes` da `sql_summary`/`app.models` (già importa `_summary_where`/`_utc_day_expr` dallo stesso modulo) → nessun ciclo (`sql_summary` non importa `sql_indices`).

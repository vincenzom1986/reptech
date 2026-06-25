# Rifinitura UX/analytics — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Applicare i 7 feedback del test utente: chiarezza in-app (conferma in alto, KPI sentiment, label/aiuto modello, tooltip interazioni), word cloud a nuvola (d3-cloud), max/min sui grafici + tema del picco.

**Architecture:** Quasi tutto frontend. Un'unica aggiunta backend **additiva**: `top_theme` sui picchi in `sql_summary` (deterministico, riusa `assign_themes`/`word_cloud`, legge solo le ≤3 settimane di picco). Helper puri testati (backend `_top_theme`, frontend `lib/extrema`); le modifiche di solo-JSX/copy si verificano con build pulita + e2e (i componenti Dashboard/MappingReview/ModelSelect non hanno harness di unit test in questo repo — coerente con il pattern esistente).

**Tech Stack:** React + TS + Vite + Tailwind + shadcn/ui + Recharts, **d3-cloud** (nuova), FastAPI + SQLAlchemy, vitest/pytest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH). Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc -b strict + vite, deve essere pulita).
- `top_theme` è **puramente additivo** sui picchi: nessun campo esistente cambia, nessuna regressione sull'output JSON (i test esistenti su `detect_peaks`/summary restano verdi). Fonte tema: **tassonomia se presente** (`assign_themes` → tema con più mention assegnate quella settimana), **altrimenti** `word_cloud(week_rows, top_n=1)` → parola; se nulla → `None`.
- Calcolo `top_theme` SOLO sulle settimane di picco (≤3) → non intacca la perf dell'onda #4.
- Evitare il **ciclo di import**: in `sql_summary.py` la tassonomia si legge con una query diretta su `ProjectThemes` (NON importare `app.api.themes`, che importa `app.api.analytics` che importa `sql_summary`).
- Colori sentiment: solo token esistenti `--pos` / `--neg` / `--muted-foreground`. Word cloud resta lazy. Termini come `<text>` SVG (selezionabili), non canvas.
- Nuova dep frontend `d3-cloud` (+ `@types/d3-cloud`). Nessun'altra dipendenza.
- Conventional Commits + trailer finale `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Backend — `top_theme` sui picchi

**Files:**
- Modify: `backend/app/metrics/sql_summary.py`
- Test: `backend/tests/test_peak_theme.py`

**Interfaces:**
- Consumes: `app.metrics.themes.assign_themes(rows, taxonomy) -> (dict[id,[rows]], int)`; `app.metrics.insights.word_cloud(rows, top_n) -> [{term,count,sentiment}]`; `app.models.ProjectThemes`; `Mention`.
- Produces: `_top_theme(rows, taxonomy, name_by_id) -> str | None`; `_enrich_peaks_with_theme(db, project_id, peaks, conds) -> list` (aggiunge `top_theme` a ciascun picco); `sql_summary(...)["peaks"]` ora ha `top_theme`.

- [ ] **Step 1: Write the failing test (unit del cuore `_top_theme`)**

`backend/tests/test_peak_theme.py`:
```python
from app.metrics.sql_summary import _top_theme

TAX = [{"id": "calcio", "name": "Calcio", "keywords": ["gol", "partita"]},
       {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]}]


def _rows(*texts):
    return [{"text": t, "sentiment": 0.0, "published_at": "2026-05-01T00:00:00+00:00"} for t in texts]


def test_top_theme_from_taxonomy():
    rows = _rows("che gol pazzesco", "altra partita", "prezzo alto")
    name_by_id = {t["id"]: t["name"] for t in TAX}
    # 2 righe → Calcio, 1 → Prezzi ⇒ tema dominante "Calcio"
    assert _top_theme(rows, TAX, name_by_id) == "Calcio"


def test_top_theme_fallback_keyword_without_taxonomy():
    rows = _rows("sciopero sciopero oggi", "sciopero nazionale")
    assert _top_theme(rows, None, {}) == "sciopero"


def test_top_theme_taxonomy_no_match_falls_back_to_keyword():
    rows = _rows("nessuna keyword qui ombrello", "ombrello ombrello")
    name_by_id = {t["id"]: t["name"] for t in TAX}
    # nessun match tassonomia ⇒ fallback alla parola più frequente
    assert _top_theme(rows, TAX, name_by_id) == "ombrello"


def test_top_theme_empty_rows_is_none():
    assert _top_theme([], TAX, {"calcio": "Calcio"}) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_peak_theme.py -v`
Expected: FAIL — `ImportError: cannot import name '_top_theme'`.

- [ ] **Step 3: Implement the helpers in `sql_summary.py`**

Aggiungi gli import in cima a `backend/app/metrics/sql_summary.py`:
```python
from app.metrics.insights import word_cloud
from app.metrics.themes import assign_themes
from app.models import Mention, ProjectThemes
```
(`Mention` è già importato — non duplicarlo; aggiungi solo `ProjectThemes` e gli altri.)

In fondo al file:
```python
def _top_theme(rows: list[dict], taxonomy: list[dict] | None, name_by_id: dict) -> str | None:
    if not rows:
        return None
    if taxonomy:
        by_theme, _ = assign_themes(rows, taxonomy)
        best = max(by_theme, key=lambda tid: len(by_theme[tid])) if by_theme else None
        if best is not None and by_theme.get(best):
            return name_by_id.get(best, best)
    wc = word_cloud(rows, top_n=1)
    return wc[0]["term"] if wc else None


def _peak_week_rows(db: Session, conds: list, week_start: str, week_end: str) -> list[dict]:
    frm = datetime.combine(date.fromisoformat(week_start), time.min, tzinfo=timezone.utc)
    to = datetime.combine(date.fromisoformat(week_end), time.max, tzinfo=timezone.utc)
    rows = db.execute(
        select(Mention.text, Mention.sentiment, Mention.published_at)
        .where(*conds, Mention.published_at >= frm, Mention.published_at <= to)
    ).all()
    return [{"text": r.text, "sentiment": r.sentiment,
             "published_at": r.published_at.isoformat() if r.published_at is not None else None}
            for r in rows]


def _enrich_peaks_with_theme(db: Session, project_id: int, peaks: list, conds: list) -> list:
    if not peaks:
        return peaks
    tax_row = (
        db.query(ProjectThemes).filter(ProjectThemes.project_id == project_id)
        .order_by(ProjectThemes.created_at.desc(), ProjectThemes.id.desc()).first()
    )
    taxonomy = tax_row.themes if tax_row else None
    name_by_id = {t["id"]: t.get("name", t["id"]) for t in (taxonomy or [])}
    for p in peaks:
        week_rows = _peak_week_rows(db, conds, p["week_start"], p["week_end"])
        p["top_theme"] = _top_theme(week_rows, taxonomy, name_by_id)
    return peaks
```

- [ ] **Step 4: Wire it into `sql_summary` (additivo)**

In `sql_summary(...)`, dopo `temp = temporal(db, conds, k=...)` e prima di costruire `out`, arricchisci i picchi:
```python
    temp = temporal(db, conds, k=float(config.get("peak_sensitivity", 2.0)))
    peaks = _enrich_peaks_with_theme(db, project_id, temp["peaks"], conds)
```
e nell'`out` usa `"peaks": peaks,` al posto di `"peaks": temp["peaks"],`.

- [ ] **Step 5: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_peak_theme.py tests/test_sql_summary.py tests/test_analytics_summary_api.py -v`
Expected: PASS (i 4 nuovi + parità invariata; i test esistenti su summary/peaks restano verdi perché `top_theme` è additivo).
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 6: Commit**

```bash
git add backend/app/metrics/sql_summary.py backend/tests/test_peak_theme.py
git commit -m "feat(analytics): top_theme sui picchi (tassonomia o keyword, additivo)"
```

---

### Task 2: Frontend — conferma in alto + KPI Pos/Neu/Neg + tooltip Interazioni

**Files:**
- Modify: `frontend/src/components/MappingReview.tsx`, `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `summary.sentiment_breakdown.{positive,neutral,negative}`; `components/ui/tooltip` (`Tooltip/TooltipTrigger/TooltipContent/TooltipProvider`).
- Produces: nessuna nuova interfaccia (modifiche di layout/copy, verificate via build + e2e).

- [ ] **Step 1: #1 — sposta "Conferma e importa" in cima (`MappingReview.tsx`)**

Nel `return` dello step 1 (il blocco che inizia con `<div className="space-y-4"><Stepper step={1} />`), porta la `Card` con il bottone **sopra** la lista dei `FileMappingCard`. Sostituisci il blocco da `<Stepper step={1} />` fino a `</div>` finale con:
```tsx
    <div className="space-y-4">
      <Stepper step={1} />
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="text-sm text-muted-foreground">{preview.files.length} file{skipped ? ` · ${skipped} saltati` : ""}</div>
          <Button onClick={handleConfirm} disabled={busy}>{busy ? "Importazione…" : "Conferma e importa"}</Button>
        </CardContent>
      </Card>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {preview.files.map((f) => (
        <FileMappingCard key={f.dataset_id} file={f} fields={fields}
          mapping={maps[f.dataset_id] ?? {}} onField={(col, fl) => setField(f.dataset_id, col, fl)} />
      ))}
    </div>
```

- [ ] **Step 2: #6 + #7 — KPI Pos/Neu/Neg + tooltip Interazioni (`Dashboard.tsx`)**

Aggiungi gli import in cima:
```tsx
import { Info } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
```
Estendi il componente `Kpi` per accettare un colore opzionale e un nodo d'aiuto opzionale:
```tsx
function Kpi({ label, value, valueClass, hint }: { label: string; value: string; valueClass?: string; hint?: React.ReactNode }) {
  return (
    <Card><CardContent className="p-4">
      <div className="flex items-center gap-1 text-xs uppercase tracking-wide text-muted-foreground">{label}{hint}</div>
      <div className={`mt-1 text-2xl font-bold tracking-tight ${valueClass ?? ""}`}>{value}</div>
    </CardContent></Card>
  );
}
```
Sostituisci la riga KPI (oggi 4 KPI con il solo "Positivi") con 6 KPI:
```tsx
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi label="Mentions" value={String(summary.total_mentions)} />
        <Kpi label="Reach totale" value={summary.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Interazioni" value={summary.total_interactions.toLocaleString("it-IT")}
          hint={
            <TooltipProvider><Tooltip>
              <TooltipTrigger asChild><Info className="h-3 w-3 cursor-help opacity-60" /></TooltipTrigger>
              <TooltipContent className="max-w-xs">Somma di like + commenti + condivisioni quando presenti nei dati; altrimenti il campo «engagement» dell'export.</TooltipContent>
            </Tooltip></TooltipProvider>
          } />
        <Kpi label="Positivi" value={String(summary.sentiment_breakdown.positive)} valueClass="text-pos" />
        <Kpi label="Neutri" value={String(summary.sentiment_breakdown.neutral)} valueClass="text-muted-foreground" />
        <Kpi label="Negativi" value={String(summary.sentiment_breakdown.negative)} valueClass="text-neg" />
      </div>
```
(NB: serve `import React` se non già presente per `React.ReactNode`; in alternativa tipizza `hint?: import("react").ReactNode`. Il file usa già React via JSX runtime — usa `ReactNode` importandolo: aggiungi `import { type ReactNode } from "react";` e usa `hint?: ReactNode`.)

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: build pulita (tsc strict). (Modifiche di solo layout/copy: verifica via build; l'aspetto si controlla nell'e2e Task 6.)

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/MappingReview.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(ux): conferma-import in alto + KPI Pos/Neu/Neg + tooltip Interazioni"
```

---

### Task 3: Frontend — label "Altro" + aiuto scelta modello

**Files:**
- Modify: `frontend/src/components/ai/ModelSelect.tsx`, `frontend/src/components/report/InsightPanel.tsx`, `frontend/src/components/themes/ThemesPanel.tsx`, `frontend/src/components/ask/AskPanel.tsx`

**Interfaces:**
- Consumes: nulla di nuovo.
- Produces: `ModelHelp` (componente caption esportato da `ModelSelect.tsx`).

- [ ] **Step 1: #3 + #4 in `ModelSelect.tsx`**

In `ModelSelect.tsx`: cambia l'opzione "Altro…" e aggiungi un componente `ModelHelp`. Sostituisci la riga dell'option:
```tsx
      <option value={OTHER}>Altro (id modello personalizzato)…</option>
```
e in fondo al file aggiungi:
```tsx
export function ModelHelp() {
  return (
    <p className="text-xs text-muted-foreground">
      Più in alto = qualità migliore, più in basso = più economico. La chiave del provider si imposta in Impostazioni.
    </p>
  );
}
```

- [ ] **Step 2: #4 — mostra `ModelHelp` nei 3 pannelli che scelgono il modello**

In ciascuno di `InsightPanel.tsx`, `ThemesPanel.tsx`, `AskPanel.tsx`:
1. estendi l'import esistente da `@/components/ai/ModelSelect` aggiungendo `ModelHelp` (es. `import { ModelCustomInput, ModelHelp, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";`).
2. subito **dopo** il blocco `<ModelCustomInput .../>` (dove compare il campo libero) inserisci `<ModelHelp />`.

Esempio (ThemesPanel/AskPanel/InsightPanel, adattando al markup locale):
```tsx
        <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
        <ModelHelp />
```

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: pulita. (I test esistenti del progetto non coprono ModelSelect a livello unit; la modifica è copy/markup → verifica build + e2e Task 6.)

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/ai/ModelSelect.tsx frontend/src/components/report/InsightPanel.tsx frontend/src/components/themes/ThemesPanel.tsx frontend/src/components/ask/AskPanel.tsx
git commit -m "feat(ux): label 'Altro' esplicita + aiuto scelta modello (ModelHelp)"
```

---

### Task 4: Frontend — max/min sui grafici + tema del picco

**Files:**
- Create: `frontend/src/lib/extrema.ts`, `frontend/src/lib/extrema.test.ts`
- Modify: `frontend/src/api.ts` (campo `top_theme` su `Peak`), `frontend/src/components/dashboard/VolumePeaks.tsx`, `frontend/src/components/dashboard/IndexCard.tsx`

**Interfaces:**
- Consumes: `WeeklyPoint`/`SeriesPoint`/`Peak` (api.ts); Recharts `ReferenceDot`.
- Produces: `minMax<T>(points: T[], valueKey: keyof T, labelKey: keyof T) -> { max: {label,value} | null; min: {label,value} | null }`; `Peak.top_theme: string | null`.

- [ ] **Step 1: Write the failing test (`lib/extrema.test.ts`)**

`frontend/src/lib/extrema.test.ts`:
```typescript
import { expect, test } from "vitest";
import { minMax } from "./extrema";

test("minMax finds max and min by value with their labels", () => {
  const pts = [
    { week_start: "2026-05-04", volume: 3 },
    { week_start: "2026-05-11", volume: 9 },
    { week_start: "2026-05-18", volume: 1 },
  ];
  const r = minMax(pts, "volume", "week_start");
  expect(r.max).toEqual({ label: "2026-05-11", value: 9 });
  expect(r.min).toEqual({ label: "2026-05-18", value: 1 });
});

test("min is the smallest value, first occurrence wins on ties", () => {
  const pts = [{ d: "a", v: 5 }, { d: "b", v: 2 }, { d: "c", v: 8 }];
  const r = minMax(pts, "v", "d");
  expect(r.max).toEqual({ label: "c", value: 8 });
  expect(r.min).toEqual({ label: "b", value: 2 });
});

test("empty array yields nulls", () => {
  expect(minMax([], "v" as never, "d" as never)).toEqual({ max: null, min: null });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/lib/extrema.test.ts`
Expected: FAIL — `minMax` non esiste.

- [ ] **Step 3: Implementa `lib/extrema.ts`**

`frontend/src/lib/extrema.ts`:
```typescript
export interface Extreme { label: string; value: number }

export function minMax<T>(points: T[], valueKey: keyof T, labelKey: keyof T): { max: Extreme | null; min: Extreme | null } {
  if (points.length === 0) return { max: null, min: null };
  let max = points[0], min = points[0];
  for (const p of points) {
    if ((p[valueKey] as number) > (max[valueKey] as number)) max = p;
    if ((p[valueKey] as number) < (min[valueKey] as number)) min = p;
  }
  return {
    max: { label: String(max[labelKey]), value: Number(max[valueKey]) },
    min: { label: String(min[labelKey]), value: Number(min[valueKey]) },
  };
}
```

- [ ] **Step 4: Verifica i test passino**

Run: `cd frontend && npx vitest run src/lib/extrema.test.ts`
Expected: PASS (3 test).

- [ ] **Step 5: Aggiungi `top_theme` a `Peak` in `api.ts`**

In `frontend/src/api.ts`, estendi l'interfaccia `Peak`:
```typescript
export interface Peak {
  label: string; week_start: string; week_end: string;
  volume: number; pct_vs_baseline: number; top_channel: string | null;
  top_theme: string | null;
}
```

- [ ] **Step 6: Marcatori max/min + tema in `VolumePeaks.tsx`**

In `frontend/src/components/dashboard/VolumePeaks.tsx`: importa l'helper e calcola gli estremi; aggiungi due `ReferenceDot` (max/min) e mostra `top_theme` nelle card dei picchi. Aggiorna gli import:
```tsx
import { minMax } from "@/lib/extrema";
```
Dentro il componente, dopo `const peakByWeek = ...`:
```tsx
  const ext = minMax(data, "volume", "week_start");
```
Nel chart, dopo i `ReferenceDot` dei picchi esistenti, aggiungi i marker max/min (stile diverso, verde/rosso tenui):
```tsx
              {ext.max && (
                <ReferenceDot x={ext.max.label} y={ext.max.value} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5}
                  label={{ value: `max ${ext.max.value}`, position: "top", fill: "hsl(var(--pos))", fontSize: 10 }} />
              )}
              {ext.min && (
                <ReferenceDot x={ext.min.label} y={ext.min.value} r={5} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5}
                  label={{ value: `min ${ext.min.value}`, position: "bottom", fill: "hsl(var(--neg))", fontSize: 10 }} />
              )}
```
Nella card di ciascun picco, dopo la riga "Canale trainante", aggiungi il tema quando presente:
```tsx
                {p.top_theme && (
                  <div className="mt-1 text-xs text-muted-foreground">Tema del picco: <span className="font-medium text-foreground">{p.top_theme}</span></div>
                )}
```

- [ ] **Step 7: Marcatori max/min in `IndexCard.tsx`**

In `frontend/src/components/dashboard/IndexCard.tsx`: aggiungi `ReferenceDot` da recharts all'import esistente e i marker max/min sulla serie. Cambia l'import:
```tsx
import { Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { minMax } from "@/lib/extrema";
```
Dentro il componente, prima del `return`:
```tsx
  const ext = minMax(series, "value", "date");
```
Dentro `<LineChart>`, dopo la `<Line>`, aggiungi:
```tsx
              {ext.max && <ReferenceDot x={ext.max.label} y={ext.max.value} r={4} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5} />}
              {ext.min && <ReferenceDot x={ext.min.label} y={ext.min.value} r={4} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5} />}
```

- [ ] **Step 8: Test + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. `extrema`); build pulita.

- [ ] **Step 9: Commit**

```bash
git add frontend/src/lib/extrema.ts frontend/src/lib/extrema.test.ts frontend/src/api.ts frontend/src/components/dashboard/VolumePeaks.tsx frontend/src/components/dashboard/IndexCard.tsx
git commit -m "feat(analytics): marker max/min su volume+indici + tema del picco (UI)"
```

---

### Task 5: Frontend — word cloud a nuvola (d3-cloud)

**Files:**
- Modify: `frontend/package.json` (dep), `frontend/src/components/dashboard/WordCloud.tsx`

**Interfaces:**
- Consumes: `WordCloudTerm` (api.ts); `d3-cloud`.
- Produces: word cloud renderizzata con layout a spirale in SVG.

- [ ] **Step 1: Installa la dipendenza**

Run: `cd frontend && npm install d3-cloud && npm install -D @types/d3-cloud`
Verifica: `node -e "require('d3-cloud'); console.log('ok')"` stampa `ok`.

- [ ] **Step 2: Riscrivi `WordCloud.tsx` con d3-cloud**

`frontend/src/components/dashboard/WordCloud.tsx`:
```tsx
import { useEffect, useRef, useState } from "react";
import cloud from "d3-cloud";
import { WordCloudTerm } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLOR: Record<string, string> = {
  positive: "hsl(var(--pos))", negative: "hsl(var(--neg))",
  neutral: "hsl(var(--muted-foreground))", unknown: "hsl(var(--muted-foreground))",
};

interface Placed { text: string; size: number; x: number; y: number; rotate: number; sentiment: string }

const W = 720, H = 320;

export function WordCloud({ terms, loading }: { terms: WordCloudTerm[]; loading: boolean }) {
  const [placed, setPlaced] = useState<Placed[]>([]);
  const sentByTerm = useRef<Record<string, string>>({});

  useEffect(() => {
    if (terms.length === 0) { setPlaced([]); return; }
    const max = Math.max(1, ...terms.map((t) => t.count));
    sentByTerm.current = Object.fromEntries(terms.map((t) => [t.term, t.sentiment]));
    const words = terms.map((t) => ({ text: t.term, size: 12 + (t.count / max) * 52 }));
    let cancelled = false;
    const layout = cloud<{ text: string; size: number }>()
      .size([W, H])
      .words(words)
      .padding(2)
      .rotate(() => (Math.random() < 0.5 ? 0 : 90))
      .font("sans-serif")
      .fontSize((d) => d.size)
      .on("end", (out) => {
        if (cancelled) return;
        setPlaced(out.map((d) => ({
          text: d.text!, size: d.size!, x: d.x!, y: d.y!, rotate: d.rotate!,
          sentiment: sentByTerm.current[d.text!] ?? "unknown",
        })));
      });
    layout.start();
    return () => { cancelled = true; layout.stop(); };
  }, [terms]);

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Word cloud</CardTitle></CardHeader>
      <CardContent>
        {loading ? (
          <p className="text-sm text-muted-foreground">Caricamento termini…</p>
        ) : terms.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun termine nel periodo.</p>
        ) : (
          <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Word cloud dei termini ricorrenti">
            <g transform={`translate(${W / 2},${H / 2})`}>
              {placed.map((p) => (
                <text key={p.text} textAnchor="middle"
                  transform={`translate(${p.x},${p.y}) rotate(${p.rotate})`}
                  style={{ fontSize: p.size, fill: COLOR[p.sentiment], fontWeight: 600, fontFamily: "sans-serif" }}>
                  {p.text}
                </text>
              ))}
            </g>
          </svg>
        )}
      </CardContent>
    </Card>
  );
}
```
(NB: `Math.random()` per la rotazione è solo estetico e gira nel browser — nessun problema di determinismo nei test, che non montano questo componente.)

- [ ] **Step 3: Build**

Run: `cd frontend && npm run build`
Expected: pulita (tsc strict deve accettare i tipi `@types/d3-cloud`). Se i tipi di `d3-cloud` dessero errore su `out.map`, i campi opzionali (`d.text!/d.x!/d.y!/d.size!/d.rotate!`) sono già gestiti con `!`.

- [ ] **Step 4: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/components/dashboard/WordCloud.tsx
git commit -m "feat(ux): word cloud a forma di nuvola (d3-cloud, SVG, colori sentiment)"
```

---

### Task 6 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npm test && npm run build` → all pass; build pulita.

---

### Task 7 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1: Avvia il verify stack** (backend ricostruito con il codice nuovo; frontend dev). Porte alt 8002/5434 + dev frontend se 8001/5433 occupate.
- [ ] **Step 2: Browser su un progetto con dati (project "test", 57k):**
  - Tab **Dati** → durante il wizard la barra **"Conferma e importa" è in cima**.
  - **Dashboard** → 6 KPI con **Positivi/Neutri/Negativi** colorati; tooltip "ⓘ" su **Interazioni**; sui grafici **Volume / Indice di Visibilità / Impatto Reputazionale** i marker **max/min**; i **picchi** mostrano il **tema** (genera prima la tassonomia nella sezione Temi, così appare un tema; senza tassonomia appare una parola-chiave).
  - **Word cloud** renderizzata **a nuvola** (termini disposti/ruotati, colori sentiment).
  - **Report / Temi / Chiedi-ai-dati** → selettore modello con **"Altro (id modello personalizzato)…"** e la riga d'aiuto **ModelHelp**.
- [ ] **Step 3:** Screenshot di Dashboard (KPI + nuvola + picchi con tema) e del wizard Dati.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 #1 conferma in alto → Task 2. #6 KPI pos/neu/neg → Task 2. #3 label Altro → Task 3. #4 aiuto modello (ModelHelp nei 3 pannelli) → Task 3. #7 tooltip interazioni → Task 2. ✓
- §3 #2 word cloud d3-cloud (SVG, colori sentiment, lazy) → Task 5. ✓
- §4.1 max/min su volume+indici (lib/extrema + VolumePeaks/IndexCard) → Task 4. §4.2 top_theme backend (tassonomia/keyword, ≤3 settimane, additivo, no ciclo import) → Task 1, mostrato in VolumePeaks → Task 4. ✓
- §5 testing: unit puri (top_theme backend T1, extrema frontend T4) + build + e2e (T6/T7). ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `_top_theme`/`_enrich_peaks_with_theme`/`_peak_week_rows` (T1) coerenti; `Peak.top_theme` aggiunto in api.ts (T4) ↔ prodotto dal backend (T1) ↔ usato in VolumePeaks (T4); `minMax(points, valueKey, labelKey)` (T4) usato in VolumePeaks/IndexCard con le chiavi giuste (`volume`/`week_start`, `value`/`date`); `ModelHelp` (T3) esportato da ModelSelect e importato nei 3 pannelli; `Kpi` esteso con `valueClass`/`hint` (T2). ✓

**Nota import ciclo:** in `sql_summary.py` la tassonomia si legge via `ProjectThemes` diretto (NO `app.api.themes`) per non creare il ciclo sql_summary→api.themes→api.analytics→sql_summary.
```

# Redesign cut-2 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cura di dettaglio di Dati/Report con al centro un wizard di mapping guidato, più un piccolo tuning: soglia picchi configurabile per progetto.

**Architecture:** Quasi tutto frontend (il payload del preview contiene già `sample_rows` e `proposed_mapping`). Helper puri in `src/lib/` (confidence/coverage/sentimentTone, testati). Il wizard `MappingReview` viene scomposto in sotto-componenti in `src/components/ingest/`. Unico tocco backend: `peak_sensitivity` nella config indici, letta da `analytics_summary` e passata a `detect_peaks`.

**Tech Stack:** Python/FastAPI/SQLAlchemy + pytest (backend); React 18 + TS + Vite + Tailwind + shadcn/ui + lucide-react + Recharts + vitest (frontend). Playwright per la verifica.

## Global Constraints

- Branch `redesign-cut2` (off `main`). **Niente nuove dipendenze pesanti** (drag-&-drop con API HTML5 native; `lucide-react` è già dipendenza).
- **Niente cambi al flusso/dati di ingest:** stesse API `preview`/`confirm`; `ConfirmFileItem = {dataset_id, mapping, source_tool}` invariato; il wizard cambia solo presentazione/UX della stessa mappatura.
- TypeScript strict; gate per task frontend = `cd frontend && npm run test -- --run` (verde) + `npm run build` (pulito). Backend: `cd backend && .venv/bin/python -m pytest` (verde). **Il binario python è `backend/.venv/bin/python`** (il bare `python` non è in PATH).
- Primitivi design system D1 (shadcn/ui, token Violet, alias `@/`). Sentiment costante: pos `--pos`/neu `--neu`/neg `--neg`. Campi chiave per la copertura = `["published_at","text","channel","author_handle","sentiment"]`. Mappa sensibilità picchi: **Bassa=3.0 / Media=2.0 / Alta=1.5**.
- Niente nuove tabelle/migrazioni (`peak_sensitivity` è un campo del JSON `IndexConfig.config` già esistente). Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Backend — modificati:** `app/metrics/indices.py` (`DEFAULT_INDEX_CONFIG`), `app/api/analytics.py` (`_validate_config`, `analytics_summary`), `tests/test_analytics_summary_api.py` (+ test peak_sensitivity), `tests/test_index_config_api.py` (+ test validazione).
**Frontend — creati:** `src/lib/{confidence,coverage,sentimentTone}.ts` (+ test), `src/components/ingest/{FileMappingCard,ColumnRow}.tsx`.
**Frontend — modificati:** `src/api.ts` (`IndexConfigData.peak_sensitivity`), `src/components/MappingReview.tsx` (riscritto come orchestratore), `src/components/UploadPanel.tsx`, `src/components/MentionsTable.tsx`, `src/components/dashboard/IndexSettings.tsx`, `src/components/report/{InsightPanel,ExportPanel}.tsx`, `CLAUDE.md`.

---

## Task 1: Backend — soglia picchi configurabile

**Files:**
- Modify: `backend/app/metrics/indices.py` (DEFAULT_INDEX_CONFIG), `backend/app/api/analytics.py` (`_validate_config`, `analytics_summary`)
- Test: `backend/tests/test_analytics_summary_api.py` (append), `backend/tests/test_index_config_api.py` (append)

**Interfaces:**
- Produces: la config indici include `peak_sensitivity` (float, default 2.0); `GET /analytics/summary` calcola `peaks` con `k = config["peak_sensitivity"]`.

- [ ] **Step 1: Failing test — summary rispetta peak_sensitivity**

Append to `backend/tests/test_analytics_summary_api.py`:
```python
def _seed_spike(db_engine):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="Spike")
        s.add(p); s.flush()
        rows = []
        # baseline: 5 settimane da 5 mention (mediana settimanale = 5)
        for wk in ["2026-01-05", "2026-01-12", "2026-01-19", "2026-01-26", "2026-02-02"]:
            for _ in range(5):
                rows.append(Mention(project_id=p.id, channel="x", sentiment=0.0,
                                    published_at=datetime.fromisoformat(f"{wk}T00:00:00+00:00")))
        # picco: 12 mention nella settimana del 2026-02-09 (12 = 2.4x mediana)
        for _ in range(12):
            rows.append(Mention(project_id=p.id, channel="news", sentiment=0.0,
                                published_at=datetime(2026, 2, 9, tzinfo=timezone.utc)))
        # coda: 5 mention
        for _ in range(5):
            rows.append(Mention(project_id=p.id, channel="x", sentiment=0.0,
                                published_at=datetime(2026, 2, 16, tzinfo=timezone.utc)))
        s.add_all(rows); s.commit()
        return p.id


def test_summary_peaks_respect_peak_sensitivity(client, db_engine):
    pid = _seed_spike(db_engine)
    # default (2.0): soglia = 2*mediana(5) = 10; picco 12 >= 10 -> 1 picco
    base = client.get(f"/projects/{pid}/analytics/summary").json()
    assert len(base["peaks"]) == 1
    # sensibilità Bassa (k=3.0): soglia = 15; picco 12 < 15 -> nessun picco
    client.put(f"/projects/{pid}/index-config", json={"config": {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "use_engagement_fallback": True, "authority_weighting": True, "peak_sensitivity": 3.0,
    }})
    hi = client.get(f"/projects/{pid}/analytics/summary").json()
    assert hi["peaks"] == []
```

Append to `backend/tests/test_index_config_api.py`:
```python
def test_index_config_rejects_bad_peak_sensitivity(client, db_engine):
    from sqlalchemy.orm import sessionmaker
    from app.models import Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.commit(); pid = p.id
    r = client.put(f"/projects/{pid}/index-config", json={"config": {
        "visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
        "use_engagement_fallback": True, "authority_weighting": True, "peak_sensitivity": -1,
    }})
    assert r.status_code == 422
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_analytics_summary_api.py::test_summary_peaks_respect_peak_sensitivity tests/test_index_config_api.py::test_index_config_rejects_bad_peak_sensitivity -v`
Expected: FAIL (summary ignores config k; validation absent).

- [ ] **Step 3: Implement — default config + validation + summary reads k**

In `backend/app/metrics/indices.py`, add `peak_sensitivity` to `DEFAULT_INDEX_CONFIG`:
```python
DEFAULT_INDEX_CONFIG: dict = {
    "visibility_weights": {"reach": 0.40, "volume": 0.25, "audience": 0.20, "amplification": 0.15},
    "use_engagement_fallback": True,
    "authority_weighting": True,
    "peak_sensitivity": 2.0,
}
```

In `backend/app/api/analytics.py`, extend `_validate_config` (after the weights check):
```python
def _validate_config(config: dict) -> None:
    weights = config.get("visibility_weights")
    if not isinstance(weights, dict):
        raise HTTPException(status_code=422, detail="visibility_weights mancante")
    total = sum(float(weights.get(k, 0.0)) for k in ("reach", "volume", "audience", "amplification"))
    if abs(total - 1.0) > 0.01:
        raise HTTPException(status_code=422, detail=f"i pesi devono sommare a 1.0 (ora {total:.2f})")
    peak = config.get("peak_sensitivity", 2.0)
    if not isinstance(peak, (int, float)) or isinstance(peak, bool) or peak <= 0:
        raise HTTPException(status_code=422, detail="peak_sensitivity deve essere un numero > 0")
```

In `analytics_summary`, read the config and pass `k`:
```python
@router.get("/projects/{project_id}/analytics/summary")
def analytics_summary(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    rows = _fetch_rows(db, project_id, frm, to, channel)
    config = _get_or_seed_config(db, project_id).config
    summary = summarize(rows)
    summary["weekly_trend"] = weekly_volume(rows)
    summary["peaks"] = detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0)))
    summary["sentiment_over_time"] = sentiment_over_time(rows)
    summary["top_authors_enriched"] = enriched_top_authors(rows)
    return summary
```

- [ ] **Step 4: Run tests (targeted + full suite)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_analytics_summary_api.py tests/test_index_config_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS; full suite green (no regressions; existing configs without `peak_sensitivity` default to 2.0 via `.get`).

- [ ] **Step 5: Commit**
```bash
git add backend/app/metrics/indices.py backend/app/api/analytics.py backend/tests/test_analytics_summary_api.py backend/tests/test_index_config_api.py
git commit -m "feat(analytics): soglia picchi configurabile (peak_sensitivity nella config indici)"
```

---

## Task 2: Frontend — helper puri (confidence, coverage, sentimentTone)

**Files:**
- Create: `frontend/src/lib/confidence.ts`, `frontend/src/lib/coverage.ts`, `frontend/src/lib/sentimentTone.ts`
- Test: `frontend/src/lib/confidence.test.ts`, `frontend/src/lib/coverage.test.ts`, `frontend/src/lib/sentimentTone.test.ts`

**Interfaces:**
- Produces:
  - `confidenceTone(c: number): { label: string; tone: "high"|"mid"|"low" }`
  - `RECOMMENDED_FIELDS: { field: string; label: string }[]`; `fieldCoverage(mapping: Record<string,string>): { field: string; label: string; covered: boolean }[]`
  - `sentimentTone(v: number|null): { label: string; tone: "pos"|"neu"|"neg"|"na" }`

- [ ] **Step 1: Write the failing tests**

`frontend/src/lib/confidence.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { confidenceTone } from "./confidence";

describe("confidenceTone", () => {
  it("maps confidence to label+tone", () => {
    expect(confidenceTone(0.9)).toEqual({ label: "alta", tone: "high" });
    expect(confidenceTone(0.6)).toEqual({ label: "media", tone: "mid" });
    expect(confidenceTone(0.2)).toEqual({ label: "bassa", tone: "low" });
    expect(confidenceTone(0)).toEqual({ label: "bassa", tone: "low" });
  });
});
```

`frontend/src/lib/coverage.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { fieldCoverage } from "./coverage";

describe("fieldCoverage", () => {
  it("flags which recommended fields are covered by a mapping", () => {
    const cov = fieldCoverage({ colA: "text", colB: "channel" });
    const byField = Object.fromEntries(cov.map((c) => [c.field, c.covered]));
    expect(byField["text"]).toBe(true);
    expect(byField["channel"]).toBe(true);
    expect(byField["published_at"]).toBe(false);
    expect(byField["author_handle"]).toBe(false);
    expect(byField["sentiment"]).toBe(false);
    expect(cov).toHaveLength(5);
  });
});
```

`frontend/src/lib/sentimentTone.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { sentimentTone } from "./sentimentTone";

describe("sentimentTone", () => {
  it("buckets sentiment with the _bucket_sentiment thresholds", () => {
    expect(sentimentTone(0.5)).toEqual({ label: "Positivo", tone: "pos" });
    expect(sentimentTone(-0.5)).toEqual({ label: "Negativo", tone: "neg" });
    expect(sentimentTone(0)).toEqual({ label: "Neutro", tone: "neu" });
    expect(sentimentTone(null)).toEqual({ label: "n/d", tone: "na" });
  });
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npm run test -- --run`
Expected: FAIL (modules not found).

- [ ] **Step 3: Implement the three helpers**

`frontend/src/lib/confidence.ts`:
```typescript
export function confidenceTone(c: number): { label: string; tone: "high" | "mid" | "low" } {
  if (c >= 0.8) return { label: "alta", tone: "high" };
  if (c >= 0.5) return { label: "media", tone: "mid" };
  return { label: "bassa", tone: "low" };
}
```

`frontend/src/lib/coverage.ts`:
```typescript
export const RECOMMENDED_FIELDS: { field: string; label: string }[] = [
  { field: "published_at", label: "data" },
  { field: "text", label: "testo" },
  { field: "channel", label: "canale" },
  { field: "author_handle", label: "autore" },
  { field: "sentiment", label: "sentiment" },
];

export function fieldCoverage(mapping: Record<string, string>): { field: string; label: string; covered: boolean }[] {
  const mapped = new Set(Object.values(mapping));
  return RECOMMENDED_FIELDS.map((f) => ({ ...f, covered: mapped.has(f.field) }));
}
```

`frontend/src/lib/sentimentTone.ts`:
```typescript
export function sentimentTone(v: number | null): { label: string; tone: "pos" | "neu" | "neg" | "na" } {
  if (v === null || v === undefined) return { label: "n/d", tone: "na" };
  if (v > 0.33) return { label: "Positivo", tone: "pos" };
  if (v < -0.33) return { label: "Negativo", tone: "neg" };
  return { label: "Neutro", tone: "neu" };
}
```

- [ ] **Step 4: Run tests + build**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde (11 test), build pulita.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/lib/confidence.ts frontend/src/lib/confidence.test.ts frontend/src/lib/coverage.ts frontend/src/lib/coverage.test.ts frontend/src/lib/sentimentTone.ts frontend/src/lib/sentimentTone.test.ts
git commit -m "feat(ui): helper puri confidence/coverage/sentimentTone (+ test)"
```

---

## Task 3: Frontend — `peak_sensitivity` in api.ts + controllo in IndexSettings

**Files:**
- Modify: `frontend/src/api.ts` (`IndexConfigData`), `frontend/src/components/dashboard/IndexSettings.tsx`

**Interfaces:**
- Consumes: `updateIndexConfig`/`getIndexConfig` (invariati).
- Produces: `IndexConfigData.peak_sensitivity?: number`; controllo "Sensibilità picchi" (Bassa/Media/Alta) in Impostazioni indici.

- [ ] **Step 1: Aggiungi il campo al tipo**

In `frontend/src/api.ts`, estendi `IndexConfigData`:
```typescript
export interface IndexConfigData {
  visibility_weights: { reach: number; volume: number; audience: number; amplification: number };
  use_engagement_fallback: boolean;
  authority_weighting: boolean;
  peak_sensitivity?: number;
}
```

- [ ] **Step 2: Aggiungi il controllo in `IndexSettings.tsx`**

Sostituisci `frontend/src/components/dashboard/IndexSettings.tsx` con (aggiunge il select sensibilità prima dei checkbox; invariato il resto):
```typescript
import { useEffect, useState } from "react";
import { IndexConfigData, getIndexConfig, updateIndexConfig } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const PEAK_OPTIONS: { label: string; value: number }[] = [
  { label: "Bassa", value: 3 },
  { label: "Media", value: 2 },
  { label: "Alta", value: 1.5 },
];

export function IndexSettings({ projectId, onSaved }: { projectId: number; onSaved: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { getIndexConfig(projectId).then(setConfig).catch((e) => setError(String(e))); }, [projectId]);
  if (!config) return <Card><CardContent className="p-5 text-sm text-muted-foreground">Caricamento impostazioni…</CardContent></Card>;

  function setWeight(k: keyof IndexConfigData["visibility_weights"], v: number) {
    setConfig((c) => c && ({ ...c, visibility_weights: { ...c.visibility_weights, [k]: v } }));
  }
  async function save() {
    if (!config) return; setError(null);
    try { await updateIndexConfig(projectId, config); onSaved(); }
    catch { setError("Salvataggio fallito: i pesi devono sommare a 1.0"); }
  }
  const total = Object.values(config.visibility_weights).reduce((a, b) => a + b, 0);

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Impostazioni indici</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-2 text-sm">
          {(["reach", "volume", "audience", "amplification"] as const).map((k) => (
            <label key={k} className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">{k}</span>
              <Input type="number" step="0.05" min="0" max="1" className="h-8 w-20"
                value={config.visibility_weights[k]} onChange={(e) => setWeight(k, Number(e.target.value))} />
            </label>
          ))}
        </div>
        <p className={`text-xs ${Math.abs(total - 1) > 0.01 ? "text-destructive" : "text-muted-foreground"}`}>Somma pesi: {total.toFixed(2)}</p>
        <label className="flex items-center justify-between gap-2 text-sm">
          <span className="text-muted-foreground">Sensibilità picchi</span>
          <select className="h-8 rounded-md border border-input bg-background px-2 text-sm"
            value={config.peak_sensitivity ?? 2}
            onChange={(e) => setConfig((c) => c && ({ ...c, peak_sensitivity: Number(e.target.value) }))}>
            {PEAK_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.authority_weighting}
            onChange={(e) => setConfig((c) => c && ({ ...c, authority_weighting: e.target.checked }))} />
          Pesa per authority (follower)
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={config.use_engagement_fallback}
            onChange={(e) => setConfig((c) => c && ({ ...c, use_engagement_fallback: e.target.checked }))} />
          Usa engagement se reach manca
        </label>
        {error && <p className="text-xs text-destructive">{error}</p>}
        <Button size="sm" onClick={save}>Salva e ricalcola</Button>
      </CardContent>
    </Card>
  );
}
```
> Nota: il valore corrente seedato di default è `2.0` → corrisponde all'opzione "Media". Se la config fosse priva del campo, `?? 2` seleziona "Media".

- [ ] **Step 3: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/api.ts frontend/src/components/dashboard/IndexSettings.tsx
git commit -m "feat(ui): controllo Sensibilità picchi in Impostazioni indici (peak_sensitivity)"
```

---

## Task 4: Frontend — wizard di mapping guidato

**Files:**
- Create: `frontend/src/components/ingest/ColumnRow.tsx`, `frontend/src/components/ingest/FileMappingCard.tsx`
- Modify: `frontend/src/components/MappingReview.tsx` (riscritto come orchestratore)

**Interfaces:**
- Consumes: `@/api` (`ColumnProposal`, `SchemaField`, `FilePreview`, `IngestPreview`, `IngestResultItem`, `ConfirmFileItem`, `confirmIngest`, `getSchemaFields`), `@/lib/{confidence,coverage}`, `@/components/ui/{card,badge,button}`.
- Produces: `MappingReview({ projectId, preview, onDone })` invariato nelle props (montato da `App.tsx`).

- [ ] **Step 1: Crea `ColumnRow.tsx`**

`frontend/src/components/ingest/ColumnRow.tsx`:
```typescript
import { ColumnProposal, SchemaField } from "@/api";
import { confidenceTone } from "@/lib/confidence";

const TONE_CLASS: Record<string, string> = {
  high: "bg-pos/15 text-pos",
  mid: "bg-amber-500/15 text-amber-600",
  low: "bg-muted text-muted-foreground",
};

export function ColumnRow({
  proposal, sample, fields, value, onChange,
}: {
  proposal: ColumnProposal;
  sample: string;
  fields: SchemaField[];
  value: string;
  onChange: (field: string) => void;
}) {
  const conf = confidenceTone(proposal.confidence);
  const ignored = value === "";
  return (
    <tr className={`border-b border-border/60 ${ignored ? "opacity-60" : ""}`}>
      <td className="py-1.5 pr-3 align-top">
        <div className="font-mono text-xs">{proposal.column}</div>
        {sample && <div className="truncate max-w-[200px] text-[11px] text-muted-foreground" title={sample}>es: {sample}</div>}
      </td>
      <td className="py-1.5 pr-3 align-top">
        <select className="h-8 w-44 rounded-md border border-input bg-background px-2 text-sm"
          value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">(ignora)</option>
          {fields.map((f) => <option key={f.field} value={f.field}>{f.field}</option>)}
        </select>
      </td>
      <td className="py-1.5 pr-3 align-top">
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE_CLASS[conf.tone]}`}>{conf.label}</span>
      </td>
      <td className="py-1.5 align-top">
        <span className="rounded bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground">{proposal.source}</span>
      </td>
    </tr>
  );
}
```

- [ ] **Step 2: Crea `FileMappingCard.tsx`**

`frontend/src/components/ingest/FileMappingCard.tsx`:
```typescript
import { FilePreview, SchemaField } from "@/api";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { fieldCoverage } from "@/lib/coverage";
import { ColumnRow } from "./ColumnRow";

function sampleFor(samples: Record<string, unknown>[], column: string): string {
  for (const row of samples) {
    const v = row[column];
    if (v !== null && v !== undefined && String(v).trim() !== "") return String(v);
  }
  return "";
}

export function FileMappingCard({
  file, fields, mapping, onField,
}: {
  file: FilePreview;
  fields: SchemaField[];
  mapping: Record<string, string>;
  onField: (column: string, field: string) => void;
}) {
  const coverage = fieldCoverage(mapping);
  const missing = coverage.filter((c) => !c.covered).length;
  const status: "ready" | "review" | "skip" = file.will_skip ? "skip" : missing === 0 ? "ready" : "review";
  const statusChip = {
    ready: <Badge variant="secondary" className="bg-pos/15 text-pos">✓ pronto</Badge>,
    review: <Badge variant="outline" className="border-amber-500/40 text-amber-600">⚠ da rivedere</Badge>,
    skip: <Badge variant="outline">saltato</Badge>,
  }[status];

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate font-mono text-sm">{file.filename}</span>
          <Badge variant="secondary" className="shrink-0">{file.granularity}</Badge>
        </div>
        {statusChip}
      </CardHeader>
      <CardContent>
        {file.warnings.map((w, i) => <p key={i} className="mb-1 text-xs text-amber-600">{w}</p>)}
        {!file.will_skip && (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">Colonna · esempio</th>
                  <th className="py-1 pr-3 font-medium">Campo canonico</th>
                  <th className="py-1 pr-3 font-medium">Confidence</th>
                  <th className="py-1 font-medium">Fonte</th>
                </tr>
              </thead>
              <tbody>
                {file.proposed_mapping.map((p) => (
                  <ColumnRow key={p.column} proposal={p} sample={sampleFor(file.sample_rows, p.column)}
                    fields={fields} value={mapping[p.column] ?? ""} onChange={(f) => onField(p.column, f)} />
                ))}
              </tbody>
            </table>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <span className="text-muted-foreground">Campi chiave:</span>
              {coverage.map((c) => (
                <span key={c.field} className={c.covered ? "text-pos" : "text-amber-600"}>{c.label} {c.covered ? "✓" : "✗"}</span>
              ))}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: Riscrivi `MappingReview.tsx` come orchestratore**

Sostituisci `frontend/src/components/MappingReview.tsx` con:
```typescript
import { useEffect, useState } from "react";
import {
  ConfirmFileItem, IngestPreview, IngestResultItem, SchemaField,
  confirmIngest, getSchemaFields,
} from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FileMappingCard } from "@/components/ingest/FileMappingCard";

function Stepper({ step }: { step: 1 | 2 }) {
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className={step === 1 ? "font-semibold text-primary" : "text-muted-foreground"}>1 · Mappatura</span>
      <span className="text-muted-foreground">→</span>
      <span className={step === 2 ? "font-semibold text-primary" : "text-muted-foreground"}>2 · Esito</span>
    </div>
  );
}

export function MappingReview({
  projectId, preview, onDone,
}: {
  projectId: number;
  preview: IngestPreview;
  onDone: () => void;
}) {
  const [fields, setFields] = useState<SchemaField[]>([]);
  const [maps, setMaps] = useState<Record<number, Record<string, string>>>(() => {
    const initial: Record<number, Record<string, string>> = {};
    for (const f of preview.files) {
      initial[f.dataset_id] = {};
      for (const c of f.proposed_mapping) if (c.canonical_field) initial[f.dataset_id][c.column] = c.canonical_field;
    }
    return initial;
  });
  const [results, setResults] = useState<IngestResultItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { getSchemaFields().then(setFields).catch(() => setFields([])); }, []);

  function setField(datasetId: number, column: string, field: string) {
    setMaps((prev) => {
      const next = { ...prev, [datasetId]: { ...prev[datasetId] } };
      if (field) next[datasetId][column] = field; else delete next[datasetId][column];
      return next;
    });
  }

  async function handleConfirm() {
    setError(null); setBusy(true);
    const items: ConfirmFileItem[] = preview.files.map((f) => ({
      dataset_id: f.dataset_id, mapping: maps[f.dataset_id] ?? {}, source_tool: f.source_tool,
    }));
    try {
      const r = await confirmIngest(projectId, preview.upload_id, items);
      setResults(r.results);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (results) {
    return (
      <div className="space-y-4">
        <Stepper step={2} />
        <div className="grid gap-3 md:grid-cols-2">
          {results.map((r) => (
            <Card key={r.dataset_id}>
              <CardContent className="p-4">
                <div className="truncate font-mono text-sm">{r.filename}</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  {r.status} — importate {r.rows_ok}/{r.rows_total}{r.rows_skipped ? ` · scartate ${r.rows_skipped}` : ""}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
        <Button onClick={onDone}>Chiudi</Button>
      </div>
    );
  }

  const skipped = preview.files.filter((f) => f.will_skip).length;
  return (
    <div className="space-y-4">
      <Stepper step={1} />
      {preview.files.map((f) => (
        <FileMappingCard key={f.dataset_id} file={f} fields={fields}
          mapping={maps[f.dataset_id] ?? {}} onField={(col, fl) => setField(f.dataset_id, col, fl)} />
      ))}
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="text-sm text-muted-foreground">{preview.files.length} file{skipped ? ` · ${skipped} saltati` : ""}</div>
          <Button onClick={handleConfirm} disabled={busy}>{busy ? "Importazione…" : "Conferma e importa"}</Button>
        </CardContent>
      </Card>
    </div>
  );
}
```

- [ ] **Step 4: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 5: Commit**
```bash
git add frontend/src/components/ingest/ frontend/src/components/MappingReview.tsx
git commit -m "feat(ui): wizard mapping guidato (card per file, valori d'esempio, confidence chip, copertura campi)"
```

---

## Task 5: Frontend — UploadPanel con drag-&-drop + lista file

**Files:**
- Modify: `frontend/src/components/UploadPanel.tsx`

**Interfaces:** invariate (`UploadPanel({ projectId, onPreview })`, `previewIngest`).

- [ ] **Step 1: Riscrivi `UploadPanel.tsx`**

Sostituisci `frontend/src/components/UploadPanel.tsx` con:
```typescript
import { useState } from "react";
import { IngestPreview, previewIngest } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function fmtSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function UploadPanel({
  projectId, onPreview,
}: {
  projectId: number;
  onPreview: (preview: IngestPreview) => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [drag, setDrag] = useState(false);

  function addFiles(list: FileList | null) {
    if (!list) return;
    setFiles((prev) => [...prev, ...Array.from(list)]);
  }
  function removeFile(i: number) { setFiles((prev) => prev.filter((_, idx) => idx !== i)); }

  async function handleUpload() {
    setError(null);
    if (files.length === 0) { setError("Seleziona uno o più file (CSV/Excel/zip)"); return; }
    setLoading(true);
    try { onPreview(await previewIngest(projectId, files)); }
    catch (e) { setError(String(e)); }
    finally { setLoading(false); }
  }

  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">Carica file</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
          className={`grid place-items-center rounded-lg border-2 border-dashed p-6 text-center text-sm transition-colors ${drag ? "border-primary bg-accent" : "border-border text-muted-foreground"}`}
        >
          <div>
            <p>Trascina qui i file (CSV · Excel · zip)</p>
            <label className="mt-2 inline-block cursor-pointer text-primary underline">
              oppure sfoglia
              <input type="file" accept=".csv,.tsv,.xlsx,.zip" multiple className="hidden"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
            </label>
          </div>
        </div>
        {files.length > 0 && (
          <ul className="space-y-1 text-sm">
            {files.map((f, i) => (
              <li key={i} className="flex items-center justify-between gap-2 rounded-md border border-border px-2 py-1">
                <span className="truncate">{f.name} <span className="text-xs text-muted-foreground">· {fmtSize(f.size)}</span></span>
                <button onClick={() => removeFile(i)} className="text-xs text-muted-foreground hover:text-destructive">rimuovi</button>
              </li>
            ))}
          </ul>
        )}
        <Button onClick={handleUpload} disabled={loading}>{loading ? "Analisi…" : "Analizza"}</Button>
        {error && <p className="text-sm text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 3: Commit**
```bash
git add frontend/src/components/UploadPanel.tsx
git commit -m "feat(ui): UploadPanel con drag-&-drop nativo + lista file selezionati"
```

---

## Task 6: Frontend — MentionsTable con chip sentiment

**Files:**
- Modify: `frontend/src/components/MentionsTable.tsx`

**Interfaces:** invariate (`MentionsTable({ projectId, reloadKey })`, `listMentions`). Consuma `@/lib/sentimentTone` (Task 2).

- [ ] **Step 1: Riscrivi `MentionsTable.tsx`**

Sostituisci `frontend/src/components/MentionsTable.tsx` con:
```typescript
import { useEffect, useState } from "react";
import { Mention, listMentions } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { sentimentTone } from "@/lib/sentimentTone";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos",
  neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground",
  na: "text-muted-foreground",
};

export function MentionsTable({ projectId, reloadKey }: { projectId: number; reloadKey: number }) {
  const [mentions, setMentions] = useState<Mention[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    listMentions(projectId)
      .then((data) => { if (!cancelled) setMentions(data); })
      .catch((e) => { if (!cancelled) setError(String(e)); });
    return () => { cancelled = true; };
  }, [projectId, reloadKey]);

  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">Mentions ({mentions.length})</CardTitle></CardHeader>
      <CardContent>
        {error && <p className="mb-2 text-sm text-destructive">{error}</p>}
        {mentions.length === 0 && !error ? (
          <p className="text-sm text-muted-foreground">Nessuna mention ancora. Carica e importa un file.</p>
        ) : (
          <div className="max-h-[480px] overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-muted/60 backdrop-blur">
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="py-1.5 pr-3 font-medium">Autore</th>
                  <th className="py-1.5 pr-3 font-medium">Testo</th>
                  <th className="py-1.5 pr-3 font-medium">Sentiment</th>
                  <th className="py-1.5 pr-3 font-medium">Like</th>
                  <th className="py-1.5 font-medium">Data</th>
                </tr>
              </thead>
              <tbody>
                {mentions.map((m) => {
                  const s = sentimentTone(m.sentiment);
                  return (
                    <tr key={m.id} className="border-b border-border/60">
                      <td className="max-w-[140px] truncate py-1.5 pr-3">{m.author_handle ?? "(n/d)"}</td>
                      <td className="max-w-[420px] truncate py-1.5 pr-3" title={m.text ?? ""}>{m.text}</td>
                      <td className="py-1.5 pr-3"><span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${TONE[s.tone]}`}>{s.label}</span></td>
                      <td className="py-1.5 pr-3">{m.likes ?? ""}</td>
                      <td className="whitespace-nowrap py-1.5">{m.published_at?.slice(0, 10) ?? ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 3: Commit**
```bash
git add frontend/src/components/MentionsTable.tsx
git commit -m "feat(ui): MentionsTable con chip sentiment, header sticky, empty state"
```

---

## Task 7: Frontend — Report (InsightPanel a blocchi + ExportPanel con icone)

**Files:**
- Modify: `frontend/src/components/report/InsightPanel.tsx`, `frontend/src/components/report/ExportPanel.tsx`

**Interfaces:** invariate (`InsightPanel({ projectId, filters })`, `ExportPanel({ projectId, filters })`, `generateInsight`/`getInsight`/`exportUrl`).

- [ ] **Step 1: Riscrivi `InsightPanel.tsx`**

Sostituisci `frontend/src/components/report/InsightPanel.tsx` con:
```typescript
import { useEffect, useState } from "react";
import { AnalyticsFilters, Insight, InsightItem, generateInsight, getInsight } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function Section({ title, items }: { title: string; items: InsightItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="rounded-lg border border-border p-3">
      <h4 className="text-sm font-semibold">{title}</h4>
      <ul className="mt-2 space-y-2">
        {items.map((it, i) => (
          <li key={i} className="text-sm">
            <span className="font-medium">{it.title}</span> — {it.detail}
            {it.evidence && (
              <blockquote className="mt-1 border-l-2 border-border pl-2 text-xs text-muted-foreground">{it.evidence}</blockquote>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function InsightPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [insight, setInsight] = useState<Insight | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { getInsight(projectId).then(setInsight).catch(() => setInsight(null)); }, [projectId]);

  async function run() {
    setError(null);
    setLoading(true);
    try { setInsight(await generateInsight(projectId, filters)); }
    catch { setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider)."); }
    finally { setLoading(false); }
  }

  const c = insight?.content;
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
        <CardTitle className="text-sm">Insight AI</CardTitle>
        <Button onClick={run} disabled={loading} size="sm">{loading ? "Genero…" : insight ? "Rigenera" : "Genera"}</Button>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!c && <p className="text-sm text-muted-foreground">Nessun insight ancora. Premi "Genera".</p>}
        {c && (
          <>
            {c.summary
              ? <p className="rounded-lg bg-muted/50 p-3 text-sm">{c.summary}</p>
              : <p className="text-sm text-muted-foreground">nessun riassunto</p>}
            <Section title="Temi" items={c.themes} />
            <Section title="Anomalie" items={c.anomalies} />
            <Section title="Raccomandazioni" items={c.recommendations} />
            {c.caveats.length > 0 && <p className="text-xs text-amber-600">Note: {c.caveats.join(" · ")}</p>}
          </>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Riscrivi `ExportPanel.tsx`**

Sostituisci `frontend/src/components/report/ExportPanel.tsx` con:
```typescript
import { Download } from "lucide-react";
import { AnalyticsFilters, exportUrl } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ExportPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  return (
    <Card>
      <CardHeader><CardTitle className="text-sm">Export</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <p className="text-xs text-muted-foreground">I file rispettano i filtri correnti (data/canale). Excel include i fogli Mentions + Summary.</p>
        <div className="flex gap-2">
          <Button asChild>
            <a href={exportUrl(projectId, "xlsx", filters)}><Download className="mr-2 h-4 w-4" /> Esporta Excel</a>
          </Button>
          <Button asChild variant="outline">
            <a href={exportUrl(projectId, "csv", filters)}><Download className="mr-2 h-4 w-4" /> Esporta CSV</a>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/components/report/InsightPanel.tsx frontend/src/components/report/ExportPanel.tsx
git commit -m "feat(ui): Report restilizzato (InsightPanel a blocchi con citazioni, ExportPanel con icone)"
```

---

## Task 8: Verifica e2e + docs (controller-run)

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Build runtime + stack** (porte ≠ 5173)
```bash
cd frontend && npm run build
# backend verify su :8001 — ricostruire l'immagine per il nuovo codice backend:
# docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend
# frontend dev su 5199 (vite.config.dev8001.mjs)
```

- [ ] **Step 2: e2e browser (Playwright, ≠5173)** — verifica: tab **Dati** → UploadPanel mostra l'area drag-&-drop e la lista file; caricando un file il **wizard** mostra card per file con stato, valori d'esempio, confidence colorata e copertura campi; "Conferma e importa" funziona e mostra l'esito; **MentionsTable** mostra i chip sentiment; tab **Report** mostra InsightPanel a blocchi + ExportPanel con icone; in **Dashboard → Impostazioni indici** il controllo "Sensibilità picchi" cambia (Bassa/Media/Alta) e dopo "Salva e ricalcola" i picchi si aggiornano. Screenshot.
> Nota tooling: l'input file è `hidden` dietro "oppure sfoglia"; per evitare il file-chooser nativo nei test, preferire `setInputFiles` sull'input nascosto.

- [ ] **Step 3: Aggiorna `CLAUDE.md`** — nota il cut-2:
```markdown
- **Redesign cut-2:** wizard mapping guidato (`components/ingest/{FileMappingCard,ColumnRow}` + `MappingReview` orchestratore; valori d'esempio da `sample_rows`, confidence come chip, copertura campi chiave via `lib/coverage`); UploadPanel drag-&-drop + lista file; MentionsTable con chip sentiment (`lib/sentimentTone`); Report restilizzato (InsightPanel a blocchi, ExportPanel con icone). Soglia picchi configurabile: `peak_sensitivity` nella config indici (default 2.0; Bassa/Media/Alta = 3/2/1.5), letta da `analytics_summary` e passata a `detect_peaks`. Frontend-only tranne il k.
```

- [ ] **Step 4: Commit**
```bash
git add CLAUDE.md
git commit -m "chore: docs redesign cut-2 e verifica e2e"
```

---

## Self-Review (completata in planning)

- **Copertura spec:** soglia picchi configurabile ✅ (Task 1, 3); helper puri ✅ (Task 2); wizard guidato (stepper, card per file, valori d'esempio, confidence chip, copertura, riepilogo, esito) ✅ (Task 4); UploadPanel drag-&-drop + lista ✅ (Task 5); MentionsTable chip sentiment ✅ (Task 6); Report InsightPanel/ExportPanel ✅ (Task 7); e2e + docs ✅ (Task 8). Code-split/guard/SQL-opt fuori scope (come da spec). ✅
- **Placeholder scan:** nessun TBD; codice completo per ogni file; le soglie confidence (0.8/0.5), la mappa picchi (3/2/1.5) e i campi chiave sono espliciti. ✅
- **Coerenza tipi/firme:** `confidenceTone`/`fieldCoverage`/`sentimentTone` consumati con le firme definite in Task 2; `MappingReview`/`UploadPanel`/`MentionsTable`/`InsightPanel`/`ExportPanel` mantengono le props montate da `App.tsx`/`Report.tsx`; `IndexConfigData.peak_sensitivity?` coerente tra api.ts (Task 3) e backend (Task 1, default 2.0); `ConfirmFileItem` invariato → nessuna regressione d'import. ✅
- **Niente nuove dipendenze:** drag-&-drop nativo; `lucide-react` (Download) già dipendente. ✅

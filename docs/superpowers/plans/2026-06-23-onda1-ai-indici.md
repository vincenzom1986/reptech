# Onda 1 — AI & indici — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permettere di scegliere il modello LLM per gli insight (fasce top/economici/gratuiti + campo libero) e mostrare gli indici proprietari con il delta rispetto al periodo precedente.

**Architecture:** Riuso del layer LLM esistente (`complete(model=...)` già pronto): si thread-a un `model` opzionale dal generatore all'endpoint; nuovo `GET /ai/models` con lista curata filtrata per chiavi provider. Per gli indici, `analytics_indices` calcola anche gli indici sulla finestra precedente di pari durata e ritorna il delta in punti; `IndexCard` mostra badge ↑/↓ + grafico trend.

**Tech Stack:** Python/FastAPI/SQLAlchemy + pytest (backend); React 18 + TS + Vite + Tailwind + shadcn/ui + Recharts + vitest (frontend). Playwright per la verifica.

## Global Constraints

- Branch `onda1-ai-indici` (off `main`). **Nessuna nuova tabella/migrazione.** Nessuna chiamata LLM reale nei test (generatore mockato via `get_insight_generator` override in `conftest`).
- Backend: `cd backend && .venv/bin/python -m pytest` (binario `backend/.venv/bin/python`; bare `python` NON in PATH). Frontend: `cd frontend && npm run test -- --run` + `npm run build` (TypeScript strict).
- **Modello per-richiesta** (non persistito), default da `settings.llm_model` (`anthropic/claude-sonnet-4-6`). Backend NON usa whitelist sul `model` (id sconosciuto → 502 esistente). Lista modelli a fasce filtrata per env key del provider (`ANTHROPIC_API_KEY`/`OPENAI_API_KEY`/`OPENROUTER_API_KEY`).
- **Delta indici in punti** (corrente − precedente), `null` senza periodo precedente. Visibilità = indicatore direzionale (min-max relativo nel periodo). Colori: su = verde, giù = rosso, per entrambi gli indici.
- Primitivi design system (shadcn, token Violet, alias `@/`). Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

## File Structure

**Backend — creati:** `app/ai/models.py`, `tests/test_ai_models_api.py`.
**Backend — modificati:** `app/ai/insight.py` (Protocol + generators `model`), `app/api/output.py` (`generate_insight ?model` + `GET /ai/models`), `app/metrics/insights.py` (`previous_window`), `app/api/analytics.py` (`analytics_indices` delta), `tests/test_insight.py`, `tests/test_insight_api.py`, `tests/test_insights.py`, `tests/test_analytics_indices_api.py`.
**Frontend — creati:** `src/lib/deltaFormat.ts` (+ test).
**Frontend — modificati:** `src/api.ts`, `src/components/report/InsightPanel.tsx`, `src/components/dashboard/IndexCard.tsx`, `src/components/dashboard/Dashboard.tsx`, `src/api.test.ts`.

---

## Task 1: Backend — insight con `model` (generatore + endpoint)

**Files:**
- Modify: `backend/app/ai/insight.py`, `backend/app/api/output.py`
- Test: `backend/tests/test_insight.py` (append), `backend/tests/test_insight_api.py` (append)

**Interfaces:**
- Produces: `InsightGenerator.generate(digest, model=None)`; `POST /projects/{id}/insight?model=<id>` inoltra `model` al generatore.

- [ ] **Step 1: Failing tests**

Append to `backend/tests/test_insight.py`:
```python
from app.ai.insight import LiteLLMInsightGenerator


def test_litellm_generator_passes_model():
    captured = {}
    def fake_complete(messages, *, model=None, **kw):
        captured["model"] = model
        return '{"summary":"x","themes":[],"anomalies":[],"recommendations":[],"caveats":[]}'
    gen = LiteLLMInsightGenerator(complete_fn=fake_complete)
    gen.generate({"d": 1}, model="openai/gpt-4o")
    assert captured["model"] == "openai/gpt-4o"
```

Append to `backend/tests/test_insight_api.py`:
```python
def test_insight_passes_model_to_generator(client, db_engine):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.main import app
    from app.api.output import get_insight_generator
    from app.models import Mention, Project

    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, text="ciao", sentiment=0.0,
                      published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit(); pid = p.id

    captured = {}
    class RecGen:
        def generate(self, digest, model=None):
            captured["model"] = model
            return {"summary": "ok", "themes": [], "anomalies": [], "recommendations": [], "caveats": []}
    app.dependency_overrides[get_insight_generator] = lambda: RecGen()

    r = client.post(f"/projects/{pid}/insight?model=anthropic/claude-haiku-4-5-20251001")
    assert r.status_code == 200
    assert captured["model"] == "anthropic/claude-haiku-4-5-20251001"
```
> Il `client` fixture (function-scoped) ri-applica gli override del conftest a ogni test e li azzera in teardown, quindi non serve ripristinare manualmente.

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_insight.py::test_litellm_generator_passes_model tests/test_insight_api.py::test_insight_passes_model_to_generator -v`
Expected: FAIL (`generate()` non accetta `model`; l'endpoint non lo inoltra).

- [ ] **Step 3: Implement**

In `backend/app/ai/insight.py`:
- Protocol (riga ~11):
```python
class InsightGenerator(Protocol):
    def generate(self, digest: dict, model: str | None = None) -> dict: ...
```
- `FakeInsightGenerator.generate`:
```python
    def generate(self, digest: dict, model: str | None = None) -> dict:
        return _coerce(self._result)
```
- `LiteLLMInsightGenerator.generate`:
```python
    def generate(self, digest: dict, model: str | None = None) -> dict:
        raw = self._complete_fn()([{"role": "user", "content": self._build_prompt(digest)}], model=model)
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce(data)
```

In `backend/app/api/output.py` `generate_insight`: add the `model` query param and pass it:
```python
@router.post("/projects/{project_id}/insight", response_model=InsightOut)
def generate_insight(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: InsightGenerator = Depends(get_insight_generator),
) -> InsightOut:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    filters = {"from": frm, "to": to, "channel": channel}
    if not rows:
        content = {"summary": "", "themes": [], "anomalies": [], "recommendations": [],
                   "caveats": ["Nessun dato per i filtri selezionati."]}
    else:
        try:
            content = generator.generate(build_digest(rows, config), model=model)
        except Exception:
            raise HTTPException(status_code=502, detail="Generazione insight non riuscita (LLM non disponibile o errore).")
    existing = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    if existing is None:
        existing = AiInsight(project_id=project_id, filters=filters, content=content)
        db.add(existing)
    else:
        existing.filters = filters
        existing.content = content
    db.commit()
    db.refresh(existing)
    return _insight_out(existing)
```

- [ ] **Step 4: Run tests (targeted + full suite)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_insight.py tests/test_insight_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS; full suite green (i test esistenti che chiamano `FakeInsightGenerator.generate(digest)` continuano a funzionare grazie al default `model=None`).

- [ ] **Step 5: Commit**
```bash
git add backend/app/ai/insight.py backend/app/api/output.py backend/tests/test_insight.py backend/tests/test_insight_api.py
git commit -m "feat(ai): insight generator accetta model; POST /insight?model lo inoltra"
```

---

## Task 2: Backend — `GET /ai/models` (lista curata filtrata per chiave)

**Files:**
- Create: `backend/app/ai/models.py`, `backend/tests/test_ai_models_api.py`
- Modify: `backend/app/api/output.py` (nuovo endpoint)

**Interfaces:**
- Produces: `GET /ai/models` → `{"default": str, "models": [{"id","label","tier","provider"}]}` (filtrata per env key).

- [ ] **Step 1: Failing test**

Create `backend/tests/test_ai_models_api.py`:
```python
def test_ai_models_filters_by_provider_key(client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    ids = [m["id"] for m in body["models"]]
    assert all(i.startswith("anthropic/") for i in ids)
    assert "anthropic/claude-sonnet-4-6" in ids
    assert not any(i.startswith("openai/") for i in ids)
    assert body["default"] == "anthropic/claude-sonnet-4-6"


def test_ai_models_empty_without_keys(client, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    body = client.get("/ai/models").json()
    assert body["models"] == []
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ai_models_api.py -v`
Expected: FAIL (404, endpoint assente).

- [ ] **Step 3: Implement**

Create `backend/app/ai/models.py`:
```python
from __future__ import annotations

import os

CURATED_MODELS: list[dict] = [
    {"id": "anthropic/claude-opus-4-8", "label": "Opus 4.8 · risultati migliori", "tier": "top", "provider": "anthropic"},
    {"id": "openai/gpt-4o", "label": "GPT-4o · alta qualità", "tier": "top", "provider": "openai"},
    {"id": "anthropic/claude-sonnet-4-6", "label": "Sonnet 4.6 · bilanciato", "tier": "balanced", "provider": "anthropic"},
    {"id": "anthropic/claude-haiku-4-5-20251001", "label": "Haiku 4.5 · veloce/economico", "tier": "cheap", "provider": "anthropic"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini · economico", "tier": "cheap", "provider": "openai"},
    {"id": "openrouter/deepseek/deepseek-chat:free", "label": "DeepSeek (gratis) · OpenRouter", "tier": "free", "provider": "openrouter"},
]

PROVIDER_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


def available_models() -> list[dict]:
    return [m for m in CURATED_MODELS if os.environ.get(PROVIDER_ENV[m["provider"]])]
```

In `backend/app/api/output.py`, add imports and the endpoint (near the top of the router section):
```python
from app.ai.models import available_models
from app.config import settings
```
```python
@router.get("/ai/models")
def ai_models() -> dict:
    return {"default": settings.llm_model, "models": available_models()}
```

- [ ] **Step 4: Run tests**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ai_models_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS; full suite green.

- [ ] **Step 5: Commit**
```bash
git add backend/app/ai/models.py backend/app/api/output.py backend/tests/test_ai_models_api.py
git commit -m "feat(ai): GET /ai/models (lista curata a fasce filtrata per chiave provider)"
```

---

## Task 3: Backend — indici con delta vs periodo precedente

**Files:**
- Modify: `backend/app/metrics/insights.py` (`previous_window`), `backend/app/api/analytics.py` (`analytics_indices`)
- Test: `backend/tests/test_insights.py` (append), `backend/tests/test_analytics_indices_api.py` (append)

**Interfaces:**
- Produces: `previous_window(start_iso, end_iso) -> tuple[str,str]`; `GET /analytics/indices` ritorna `visibility.delta` e `reputational_impact.delta` (`float | None`).

- [ ] **Step 1: Failing tests**

Append to `backend/tests/test_insights.py`:
```python
from app.metrics.insights import previous_window


def test_previous_window_equal_duration_immediately_before():
    assert previous_window("2026-05-01", "2026-05-10") == ("2026-04-21", "2026-04-30")
    assert previous_window("2026-05-01T12:00:00+00:00", "2026-05-01T23:00:00+00:00") == ("2026-04-30", "2026-04-30")
```

Append to `backend/tests/test_analytics_indices_api.py`:
```python
def test_indices_delta_vs_previous_period(client, db_engine):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        # finestra corrente [05-01,05-02] (durata 2g) -> finestra precedente [04-29,04-30]
        # periodo precedente: sentiment negativo; periodo corrente: positivo
        for d in [29, 30]:
            s.add(Mention(project_id=p.id, channel="x", sentiment=-1.0, reach=10,
                          published_at=datetime(2026, 4, d, tzinfo=timezone.utc)))
        for d in [1, 2]:
            s.add(Mention(project_id=p.id, channel="x", sentiment=1.0, reach=10,
                          published_at=datetime(2026, 5, d, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/indices?from=2026-05-01&to=2026-05-02").json()
    assert body["reputational_impact"]["delta"] is not None
    assert body["reputational_impact"]["delta"] > 0  # da negativo a positivo
    assert "delta" in body["visibility"]


def test_indices_delta_null_without_previous(client, db_engine):
    from datetime import datetime, timezone
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P2"); s.add(p); s.flush()
        for d in [1, 2]:
            s.add(Mention(project_id=p.id, channel="x", sentiment=1.0, reach=10,
                          published_at=datetime(2026, 5, d, tzinfo=timezone.utc)))
        s.commit(); pid = p.id
    body = client.get(f"/projects/{pid}/analytics/indices?from=2026-05-01&to=2026-05-02").json()
    assert body["reputational_impact"]["delta"] is None
    assert body["visibility"]["delta"] is None
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_insights.py::test_previous_window_equal_duration_immediately_before tests/test_analytics_indices_api.py -v`
Expected: FAIL (`previous_window` assente; `delta` non nel payload).

- [ ] **Step 3: Implement `previous_window`**

Append to `backend/app/metrics/insights.py`:
```python
def previous_window(start_iso: str, end_iso: str) -> tuple[str, str]:
    s = date.fromisoformat(start_iso[:10])
    e = date.fromisoformat(end_iso[:10])
    duration = (e - s).days + 1
    prev_end = s - timedelta(days=1)
    prev_start = prev_end - timedelta(days=duration - 1)
    return prev_start.isoformat(), prev_end.isoformat()
```
> `date` e `timedelta` sono già importati in `insights.py` (`from datetime import date, timedelta`).

- [ ] **Step 4: Implement the delta in `analytics_indices`**

Replace `analytics_indices` in `backend/app/api/analytics.py` with (aggiunge il calcolo del delta; il resto invariato). Aggiungi `previous_window` all'import esistente da `app.metrics.insights`:
```python
from app.metrics.insights import (
    detect_peaks, enriched_top_authors, previous_window, sentiment_over_time, weekly_volume, word_cloud,
)
```
```python
@router.get("/projects/{project_id}/analytics/indices")
def analytics_indices(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    if not rows:
        return {
            "visibility": {"value": 0.0, "series": [], "weights": config["visibility_weights"],
                           "basis": "min-max giornaliero nel periodo", "delta": None},
            "reputational_impact": {"value": 0.0, "series": [], "coverage": 0.0, "fallbacks": [], "delta": None},
            "insufficient_data": True,
        }
    components = daily_visibility_components(rows)
    visibility = visibility_index(components, config["visibility_weights"])
    visibility["weights"] = config["visibility_weights"]
    visibility["basis"] = "min-max giornaliero nel periodo"
    reputational = reputational_impact_index(rows, config)

    vis_delta = None
    rep_delta = None
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel)
        if prev_rows:
            prev_comps = daily_visibility_components(prev_rows)
            if prev_comps:
                prev_vis = visibility_index(prev_comps, config["visibility_weights"])
                vis_delta = round(visibility["value"] - prev_vis["value"], 1)
            prev_rep = reputational_impact_index(prev_rows, config)
            rep_delta = round(reputational["value"] - prev_rep["value"], 1)
    visibility["delta"] = vis_delta
    reputational["delta"] = rep_delta

    return {
        "visibility": visibility,
        "reputational_impact": reputational,
        "insufficient_data": len(components) < 2,
    }
```

- [ ] **Step 5: Run tests (targeted + full suite)**

Run: `cd backend && .venv/bin/python -m pytest tests/test_insights.py tests/test_analytics_indices_api.py -v && .venv/bin/python -m pytest -q`
Expected: PASS; full suite green.

- [ ] **Step 6: Commit**
```bash
git add backend/app/metrics/insights.py backend/app/api/analytics.py backend/tests/test_insights.py backend/tests/test_analytics_indices_api.py
git commit -m "feat(analytics): indici con delta vs periodo precedente (previous_window)"
```

---

## Task 4: Frontend — api.ts (modelli + delta) + helper `deltaFormat`

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/lib/deltaFormat.ts`, `frontend/src/lib/deltaFormat.test.ts`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Produces: `AiModel`, `getAiModels()`, `generateInsight(projectId, filters, model?)`, `IndicesResult.*.delta`, `deltaLabel(d)`.

- [ ] **Step 1: Failing tests**

Create `frontend/src/lib/deltaFormat.test.ts`:
```typescript
import { describe, it, expect } from "vitest";
import { deltaLabel } from "./deltaFormat";

describe("deltaLabel", () => {
  it("formats up/down/flat and null", () => {
    expect(deltaLabel(5.2)).toEqual({ text: "↑ +5.2", tone: "up" });
    expect(deltaLabel(-3.1)).toEqual({ text: "↓ -3.1", tone: "down" });
    expect(deltaLabel(0)).toEqual({ text: "=", tone: "flat" });
    expect(deltaLabel(null)).toBeNull();
  });
});
```

Append to `frontend/src/api.test.ts` (extend the import line to add `getAiModels`):
```typescript
test("getAiModels fetches the models endpoint", async () => {
  const fake = { default: "anthropic/claude-sonnet-4-6", models: [{ id: "anthropic/claude-sonnet-4-6", label: "Sonnet", tier: "balanced", provider: "anthropic" }] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getAiModels();
  expect(out.default).toBe("anthropic/claude-sonnet-4-6");
  expect(spy).toHaveBeenCalledWith("/api/ai/models");
});

test("generateInsight includes model in the query when provided", async () => {
  const fake = { content: { summary: "s", themes: [], anomalies: [], recommendations: [], caveats: [] }, filters: null, created_at: null };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await generateInsight(5, { channel: "x" }, "openai/gpt-4o");
  expect(spy).toHaveBeenCalledWith("/api/projects/5/insight?channel=x&model=openai%2Fgpt-4o", expect.objectContaining({ method: "POST" }));
});
```
> Aggiorna l'import in cima a `api.test.ts` per includere `getAiModels` (è già presente `generateInsight`).

- [ ] **Step 2: Run to verify they fail**

Run: `cd frontend && npm run test -- --run`
Expected: FAIL (`deltaLabel`/`getAiModels` assenti; `generateInsight` non aggiunge `model`).

- [ ] **Step 3: Implement `deltaFormat.ts`**

Create `frontend/src/lib/deltaFormat.ts`:
```typescript
export function deltaLabel(d: number | null): { text: string; tone: "up" | "down" | "flat" } | null {
  if (d === null || d === undefined) return null;
  if (d > 0) return { text: `↑ +${d}`, tone: "up" };
  if (d < 0) return { text: `↓ ${d}`, tone: "down" };
  return { text: "=", tone: "flat" };
}
```

- [ ] **Step 4: Implement the api.ts changes**

In `frontend/src/api.ts`:
- Add the model types (near the other interfaces):
```typescript
export interface AiModel { id: string; label: string; tier: string; provider: string }
export interface AiModelsResponse { default: string; models: AiModel[] }

export async function getAiModels(): Promise<AiModelsResponse> {
  const r = await fetch(`${BASE}/ai/models`);
  if (!r.ok) throw new Error(`getAiModels failed: ${r.status}`);
  return r.json();
}
```
- Extend `IndicesResult` with `delta`:
```typescript
export interface IndicesResult {
  visibility: { value: number; series: SeriesPoint[]; weights: Record<string, number>; basis: string; delta: number | null };
  reputational_impact: { value: number; series: SeriesPoint[]; coverage: number; fallbacks: string[]; delta: number | null };
  insufficient_data: boolean;
}
```
- Replace `generateInsight` to accept an optional `model`:
```typescript
export async function generateInsight(projectId: number, filters: AnalyticsFilters = {}, model?: string): Promise<Insight> {
  const p = new URLSearchParams();
  if (filters.from) p.set("from", filters.from);
  if (filters.to) p.set("to", filters.to);
  if (filters.channel) p.set("channel", filters.channel);
  if (model) p.set("model", model);
  const s = p.toString();
  const r = await fetch(`${BASE}/projects/${projectId}/insight${s ? `?${s}` : ""}`, { method: "POST" });
  if (!r.ok) throw new Error(`generateInsight failed: ${r.status}`);
  return r.json();
}
```
> Nota: `URLSearchParams` codifica `/` come `%2F` (es. `openai/gpt-4o` → `openai%2Fgpt-4o`), coerente col test.

- [ ] **Step 5: Run tests + build**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde (esistenti + nuovi), build pulita.

- [ ] **Step 6: Commit**
```bash
git add frontend/src/api.ts frontend/src/lib/deltaFormat.ts frontend/src/lib/deltaFormat.test.ts frontend/src/api.test.ts
git commit -m "feat(ui): api.ts modelli AI + delta indici + helper deltaFormat"
```

---

## Task 5: Frontend — selettore modello in InsightPanel

**Files:**
- Modify: `frontend/src/components/report/InsightPanel.tsx`

**Interfaces:**
- Consumes: `getAiModels`, `generateInsight(projectId, filters, model?)` (Task 4).

- [ ] **Step 1: Riscrivi `InsightPanel.tsx`**

Sostituisci `frontend/src/components/report/InsightPanel.tsx` con (aggiunge il selettore modello a fasce + "Altro…"; invariato il resto della resa insight):
```typescript
import { useEffect, useState } from "react";
import { AiModel, AnalyticsFilters, Insight, InsightItem, generateInsight, getAiModels, getInsight } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const TIER_LABEL: Record<string, string> = { top: "Migliori", balanced: "Bilanciati", cheap: "Economici", free: "Gratuiti" };
const TIER_ORDER = ["top", "balanced", "cheap", "free"];
const OTHER = "__other__";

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
  const [models, setModels] = useState<AiModel[]>([]);
  const [model, setModel] = useState<string>("");
  const [custom, setCustom] = useState<string>("");

  useEffect(() => { getInsight(projectId).then(setInsight).catch(() => setInsight(null)); }, [projectId]);
  useEffect(() => {
    getAiModels().then((r) => {
      setModels(r.models);
      setModel(r.models.some((m) => m.id === r.default) ? r.default : (r.models[0]?.id ?? OTHER));
    }).catch(() => { setModels([]); setModel(OTHER); });
  }, []);

  async function run() {
    setError(null);
    setLoading(true);
    const chosen = model === OTHER ? custom.trim() : model;
    try { setInsight(await generateInsight(projectId, filters, chosen || undefined)); }
    catch { setError("Generazione non riuscita (LLM non disponibile o nessuna chiave provider)."); }
    finally { setLoading(false); }
  }

  const grouped = TIER_ORDER
    .map((tier) => ({ tier, items: models.filter((m) => m.tier === tier) }))
    .filter((g) => g.items.length > 0);

  const c = insight?.content;
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
        <CardTitle className="text-sm">Insight AI</CardTitle>
        <div className="flex items-center gap-2">
          <select className="h-8 max-w-[200px] rounded-md border border-input bg-background px-2 text-xs"
            value={model} onChange={(e) => setModel(e.target.value)} aria-label="Modello">
            {grouped.map((g) => (
              <optgroup key={g.tier} label={TIER_LABEL[g.tier] ?? g.tier}>
                {g.items.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
              </optgroup>
            ))}
            <option value={OTHER}>Altro…</option>
          </select>
          <Button onClick={run} disabled={loading} size="sm">{loading ? "Genero…" : insight ? "Rigenera" : "Genera"}</Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {model === OTHER && (
          <input className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
            placeholder="id modello LiteLLM (es. openrouter/...:free)" value={custom}
            onChange={(e) => setCustom(e.target.value)} />
        )}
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

- [ ] **Step 2: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 3: Commit**
```bash
git add frontend/src/components/report/InsightPanel.tsx
git commit -m "feat(ui): selettore modello LLM (fasce + Altro) in InsightPanel"
```

---

## Task 6: Frontend — IndexCard con delta + grafico trend; Dashboard wiring

**Files:**
- Modify: `frontend/src/components/dashboard/IndexCard.tsx`, `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: `deltaLabel` (Task 4), `IndicesResult.*.delta` (Task 3/4).

- [ ] **Step 1: Riscrivi `IndexCard.tsx`**

Sostituisci `frontend/src/components/dashboard/IndexCard.tsx` con (prop `delta`, badge, grafico trend ingrandito):
```typescript
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";

const TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos",
  down: "bg-neg/15 text-neg",
  flat: "bg-muted text-muted-foreground",
};

export function IndexCard({
  title, value, series, subtitle, footnotes, delta,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[]; delta?: number | null;
}) {
  const d = deltaLabel(delta ?? null);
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
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-600">{f}</p>)}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: Passa il delta in `Dashboard.tsx`**

In `frontend/src/components/dashboard/Dashboard.tsx`, nelle due `IndexCard` aggiungi la prop `delta` (lascia invariato il resto):
```typescript
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta} />
```

- [ ] **Step 3: Verifica build + test**

Run: `cd frontend && npm run test -- --run && npm run build`
Expected: vitest verde, build pulita.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/components/dashboard/IndexCard.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "feat(ui): IndexCard con delta vs periodo precedente + grafico trend"
```

---

## Task 7: Verifica e2e + docs (controller-run)

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Build + stack** (porte ≠ 5173)
```bash
cd frontend && npm run build
# backend verify su :8001 — ricostruire l'immagine: docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend
# frontend dev su 5199
```

- [ ] **Step 2: e2e Playwright (≠5173)** — nel tab **Report** il selettore modello mostra le fasce (Migliori/Bilanciati/Economici/Gratuiti, secondo le chiavi presenti) + "Altro…"; scegliendo "Altro…" appare il campo libero. Nella **Dashboard**, su un progetto con **due periodi** di dati, le card indici mostrano il **badge delta** (↑/↓) e il **grafico trend** (assi+tooltip). Screenshot.
> Nota: senza chiavi provider il selettore mostra solo "Altro…" (corretto). Il delta appare solo se esiste un periodo precedente con dati.

- [ ] **Step 3: Aggiorna `CLAUDE.md`**:
```markdown
- **Onda 1 (AI & indici):** scelta del modello LLM per gli insight — `app/ai/models.py` (lista curata a fasce top/balanced/cheap/free, filtrata per env key provider), `GET /ai/models`, `POST /insight?model=` inoltra il modello al generatore (nessuna whitelist; default da `settings.llm_model`); frontend `InsightPanel` con select a fasce + "Altro…". Indici con trend: `analytics_indices` calcola gli indici anche sulla finestra precedente (`previous_window`) e ritorna `delta` in punti; `IndexCard` mostra badge ↑/↓ + grafico trend. Niente nuove tabelle.
```

- [ ] **Step 4: Commit**
```bash
git add CLAUDE.md
git commit -m "chore: docs Onda 1 (AI & indici) e verifica e2e"
```

---

## Self-Review (completata in planning)

- **Copertura spec:** generatore `model` + endpoint `?model` ✅ (Task 1); `/ai/models` a fasce filtrate ✅ (Task 2); indici delta vs periodo precedente ✅ (Task 3); api.ts modelli/delta + `deltaFormat` ✅ (Task 4); selettore modello a fasce + Altro ✅ (Task 5); IndexCard delta + trend chart ✅ (Task 6); e2e + docs ✅ (Task 7). Persistenza modello e Onda 2 fuori scope. ✅
- **Placeholder scan:** nessun TBD; codice completo; lista modelli e mappa provider esplicite; formula delta e `previous_window` esplicite.
- **Coerenza tipi/firme:** `generate(digest, model=None)` coerente tra Protocol/Fake/LiteLLM (Task 1) e l'uso nell'endpoint; `AiModel`/`getAiModels`/`generateInsight(…, model?)` coerenti tra api.ts (Task 4) e InsightPanel (Task 5); `IndicesResult.*.delta` coerente tra backend (Task 3), api.ts (Task 4) e IndexCard/Dashboard (Task 6); `deltaLabel` firma coerente (Task 4 → 6). `previous_window` usa `date`/`timedelta` già importati in insights.py.
- **Note:** `/ai/models` legge `os.environ` direttamente (le chiavi provider non sono in `Settings`, sono env lette da litellm); i test usano `monkeypatch.setenv/delenv`. Gli id dei modelli gratuiti sono estendibili nella costante.

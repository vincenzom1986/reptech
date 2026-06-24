# Ask-your-data · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Q&A in linguaggio naturale sui dati di un progetto: l'LLM risponde ancorandosi a fatti calcolati dalle nostre funzioni, con slicing data/canale estratto dalla domanda e validato deterministicamente.

**Architecture:** Endpoint `POST /ask` a due passaggi LLM attorno a un ricalcolo deterministico — estrazione filtro (LLM #1) → validazione (nostro codice) → `build_qa_context` ricco (nostre funzioni pure) → risposta ancorata (LLM #2). Nuova sezione frontend "Chiedi ai dati", single-shot. Nessuna migrazione, nessun raw a query-time.

**Tech Stack:** FastAPI + SQLAlchemy + LiteLLM (backend); React + TS + Vite + vitest (frontend). Test backend `pytest` (SQLite, `FakeAskGenerator`, nessun LLM reale).

## Global Constraints

- **I numeri non vengono mai dall'LLM:** il filtro estratto è validato deterministicamente; il digest è calcolato dalle nostre funzioni pure; il prompt di risposta vieta di inventare e impone di citare i fatti e dichiarare i buchi.
- Due passaggi LLM via `app.ingest.ai.llm.complete(messages, *, model=...)` (lazy import). **Nessuna chiamata LLM reale nei test** (`FakeAskGenerator`, override in `conftest`). Modello sconosciuto → **502**; errore LLM → 502; progetto inesistente → 404.
- `validate_filter` PURA: canale tenuto solo se combacia (case-insensitive) con un canale reale → valore canonico, altrimenti null; date ISO clampate a `[date_min, date_max]`; `from>to` → scartate; se tutto null → fallback ai filtri UI passati.
- **Fetta vuota (0 righe) → corto-circuito:** risposta "Nessun dato…" SENZA la 2ª chiamata LLM.
- Analytics on-the-fly su colonne canoniche (riuso `_fetch_rows`, niente `raw` a query-time). Nessuna migrazione/colonna. Nessuna nuova dipendenza (riuso `ModelSelect` Onda 2). Backend in italiano per le risposte; `used_filter` mostrato in UI.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`. Spec: `docs/superpowers/specs/2026-06-24-ask-your-data-design.md`.

---

## File Structure

**Backend (create):**
- `backend/app/ai/ask.py` — `build_qa_context` + `AskGenerator` (Protocol/LiteLLM/Fake) + `_coerce_filter`.
- `backend/app/api/ask.py` — `validate_filter`, endpoint `POST /ask`, `get_ask_generator`, helper canali/date.
- Test: `backend/tests/test_ask_context.py`, `backend/tests/test_ask_api.py`.

**Backend (modify):**
- `backend/app/main.py` — include `ask.router`.
- `backend/tests/conftest.py` — override `get_ask_generator`.

**Frontend (create):**
- `frontend/src/components/ask/AskPanel.tsx`.

**Frontend (modify):**
- `frontend/src/api.ts` (+ `api.test.ts`) — `AskResult` + `askData`.
- `frontend/src/components/layout/Sidebar.tsx` — `Section` + NAV "ask".
- `frontend/src/App.tsx` — titolo + render sezione.

---

## Task 1: `build_qa_context` (puro)

**Files:**
- Create: `backend/app/ai/ask.py`
- Test: `backend/tests/test_ask_context.py`

**Interfaces:**
- Consumes: `summarize`, `daily_visibility_components` (`app.metrics.aggregate`); `post_type_breakdown`, `sentiment_over_time`, `weekly_volume`, `detect_peaks` (`app.metrics.insights`); `visibility_index`, `reputational_impact_index` (`app.metrics.indices`); `theme_breakdown` (`app.metrics.themes`).
- Produces: `build_qa_context(rows: list[dict], config: dict, taxonomy: list[dict] | None = None) -> dict`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_ask_context.py`:
```python
from app.ai.ask import build_qa_context
from app.metrics.indices import DEFAULT_INDEX_CONFIG


def test_build_qa_context_has_core_facts():
    rows = [{"text": "a", "sentiment": 1.0, "reach": 10, "channel": "x", "likes": 2,
             "post_type": "post", "published_at": "2026-05-01T00:00:00+00:00"}]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG)
    assert ctx["totals"]["mentions"] == 1
    assert ctx["totals"]["interactions"] == 2
    assert "sentiment_breakdown" in ctx
    assert "conversation_types" in ctx
    assert "visibility_index" in ctx and "reputational_index" in ctx
    assert "themes" not in ctx  # nessuna tassonomia fornita


def test_build_qa_context_includes_themes_when_taxonomy_given():
    rows = [{"text": "consegna lenta", "sentiment": 0.0, "post_type": "reply",
             "published_at": "2026-05-01T00:00:00+00:00"}]
    tax = [{"id": "consegne", "name": "Consegne", "description": "", "keywords": ["consegna"]}]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG, tax)
    assert "themes" in ctx
    assert ctx["themes"][0]["id"] == "consegne"


def test_build_qa_context_caps_top_authors_and_posts():
    rows = [{"author_handle": f"@u{i}", "text": f"t{i}", "reach": i, "sentiment": 0.0,
             "published_at": "2026-05-01T00:00:00+00:00"} for i in range(20)]
    ctx = build_qa_context(rows, DEFAULT_INDEX_CONFIG)
    assert len(ctx["top_authors"]) <= 10
    assert len(ctx["top_posts"]) <= 5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.ai.ask'`.

- [ ] **Step 3: Implement `build_qa_context` in `app/ai/ask.py`**

`backend/app/ai/ask.py`:
```python
from __future__ import annotations

from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index
from app.metrics.insights import detect_peaks, post_type_breakdown, sentiment_over_time, weekly_volume
from app.metrics.themes import theme_breakdown


def build_qa_context(rows: list[dict], config: dict, taxonomy: list[dict] | None = None) -> dict:
    summary = summarize(rows)
    components = daily_visibility_components(rows)
    vis = visibility_index(components, config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    ctx: dict = {
        "totals": {
            "mentions": summary["total_mentions"],
            "reach": summary["total_reach"],
            "engagement": summary["total_engagement"],
            "interactions": summary["total_interactions"],
        },
        "sentiment_breakdown": summary["sentiment_breakdown"],
        "trend": summary["trend"],
        "channel_breakdown": summary["channel_breakdown"],
        "top_authors": summary["top_authors"][:10],
        "top_posts": [
            {k: p.get(k) for k in ("author_handle", "text", "reach", "sentiment")}
            for p in summary["top_posts"][:5]
        ],
        "conversation_types": post_type_breakdown(rows),
        "sentiment_over_time": sentiment_over_time(rows),
        "weekly_volume": weekly_volume(rows),
        "peaks": detect_peaks(rows, k=float(config.get("peak_sensitivity", 2.0))),
        "visibility_index": vis["value"],
        "reputational_index": rep["value"],
    }
    if taxonomy:
        ctx["themes"] = theme_breakdown(rows, None, taxonomy, config)["themes"]
    return ctx
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ai/ask.py backend/tests/test_ask_context.py
git commit -m "feat(ask): build_qa_context (digest ricco ancorato per il Q&A)"
```

---

## Task 2: `AskGenerator` (Protocol + LiteLLM + Fake)

**Files:**
- Modify: `backend/app/ai/ask.py`
- Test: `backend/tests/test_ask_context.py` (aggiunge test al generatore)

**Interfaces:**
- Consumes: `app.ingest.ai.llm.complete` (lazy import).
- Produces:
  - `AskGenerator` Protocol: `extract_filter(self, question, channels, date_min, date_max, model=None) -> dict` (chiavi `from`/`to`/`channel`) e `answer(self, question, context, model=None) -> str`.
  - `LiteLLMAskGenerator`, `FakeAskGenerator(filter=None, answer="risposta fake")` (con `.calls` list per testare il corto-circuito), `_coerce_filter(data) -> dict`.

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_ask_context.py`:
```python
from app.ai.ask import FakeAskGenerator, _coerce_filter


def test_coerce_filter_defensive():
    assert _coerce_filter({"from": "2026-02-01", "to": None, "channel": "X"}) == {"from": "2026-02-01", "to": None, "channel": "X"}
    assert _coerce_filter("garbage") == {"from": None, "to": None, "channel": None}
    assert _coerce_filter({"from": ""}) == {"from": None, "to": None, "channel": None}


def test_fake_ask_generator_records_calls():
    g = FakeAskGenerator(filter={"channel": "X"}, answer="ok")
    assert g.extract_filter("q", ["X"], None, None)["channel"] == "X"
    assert g.answer("q", {}) == "ok"
    assert g.calls == ["extract", "answer"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py -k "coerce_filter or fake_ask" -v`
Expected: FAIL — `ImportError: cannot import name 'FakeAskGenerator'`.

- [ ] **Step 3: Add the generator to `app/ai/ask.py`**

At the top of `backend/app/ai/ask.py`, add to the imports:
```python
import json
import re
from typing import Callable, Protocol
```
Append after `build_qa_context`:
```python
_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


class AskGenerator(Protocol):
    def extract_filter(self, question: str, channels: list[str], date_min: str | None,
                       date_max: str | None, model: str | None = None) -> dict: ...
    def answer(self, question: str, context: dict, model: str | None = None) -> str: ...


def _coerce_filter(data: object) -> dict:
    out = {"from": None, "to": None, "channel": None}
    if isinstance(data, dict):
        for k in ("from", "to", "channel"):
            v = data.get(k)
            out[k] = str(v) if v not in (None, "") else None
    return out


class FakeAskGenerator:
    def __init__(self, filter: dict | None = None, answer: str = "risposta fake") -> None:
        self._filter = filter or {"from": None, "to": None, "channel": None}
        self._answer = answer
        self.calls: list[str] = []

    def extract_filter(self, question, channels, date_min, date_max, model=None) -> dict:
        self.calls.append("extract")
        return _coerce_filter(self._filter)

    def answer(self, question, context, model=None) -> str:
        self.calls.append("answer")
        return self._answer


class LiteLLMAskGenerator:
    def __init__(self, complete_fn: Callable[..., str] | None = None) -> None:
        self._complete = complete_fn

    def _complete_fn(self) -> Callable[..., str]:
        if self._complete is not None:
            return self._complete
        from app.ingest.ai.llm import complete

        return complete

    def extract_filter(self, question, channels, date_min, date_max, model=None) -> dict:
        prompt = (
            "Estrai un filtro temporale e di canale dalla domanda su un dataset di social listening. "
            f"Canali disponibili: {json.dumps(channels, ensure_ascii=False)}. "
            f"Intervallo date del dataset: da {date_min} a {date_max}. "
            "Se la domanda non indica un periodo o un canale, lascia i campi a null. "
            "Usa SOLO canali dalla lista. Date in formato YYYY-MM-DD.\n"
            f"Domanda: {question}\n"
            'Rispondi SOLO con JSON: {"from": "YYYY-MM-DD"|null, "to": "YYYY-MM-DD"|null, "channel": "..."|null}'
        )
        raw = self._complete_fn()([{"role": "user", "content": prompt}], model=model)
        match = _JSON_BLOCK.search(raw or "")
        try:
            data = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            data = {}
        return _coerce_filter(data)

    def answer(self, question, context, model=None) -> str:
        prompt = (
            "Sei un analista di social listening. Rispondi alla domanda in ITALIANO usando ESCLUSIVAMENTE "
            "i fatti pre-calcolati forniti. NON inventare numeri. Cita i numeri che usi. "
            "Se il dato richiesto non è nei fatti, dillo esplicitamente.\n"
            f"Fatti (JSON):\n{json.dumps(context, ensure_ascii=False, default=str)}\n\n"
            f"Domanda: {question}"
        )
        return self._complete_fn()([{"role": "user", "content": prompt}], model=model) or ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py -v`
Expected: PASS (all, including Task 1's).

- [ ] **Step 5: Commit**

```bash
git add backend/app/ai/ask.py backend/tests/test_ask_context.py
git commit -m "feat(ask): AskGenerator (LiteLLM/Fake) estrazione filtro + risposta ancorata"
```

---

## Task 3: `validate_filter` + endpoint `POST /ask`

**Files:**
- Create: `backend/app/api/ask.py`
- Modify: `backend/app/main.py`, `backend/tests/conftest.py`
- Test: `backend/tests/test_ask_api.py`

**Interfaces:**
- Consumes: `build_qa_context`, `AskGenerator`, `LiteLLMAskGenerator` (Task 1/2); `_fetch_rows`, `_get_or_seed_config`, `_require_project` (`app.api.analytics`); `_latest_taxonomy` (`app.api.themes`); `Mention` model.
- Produces:
  - `validate_filter(raw, channels, date_min, date_max, fallback) -> dict`.
  - `get_ask_generator() -> AskGenerator`.
  - `POST /projects/{id}/ask` (body `AskRequest{question, model?}`; query `from`/`to`/`channel`) → `{answer, used_filter, caveats}`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/test_ask_api.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.ask import validate_filter
from app.models import Mention, Project


def test_validate_filter_drops_unknown_channel_and_clamps_dates():
    out = validate_filter(
        {"from": "2020-01-01", "to": "2099-12-31", "channel": "NOPE"},
        channels=["TWITTER", "WEB"],
        date_min="2026-05-01T00:00:00+00:00", date_max="2026-05-10T00:00:00+00:00",
        fallback={"from": None, "to": None, "channel": None},
    )
    assert out["channel"] is None       # canale ignoto scartato
    assert out["from"] == "2026-05-01"  # clamp al minimo
    assert out["to"] == "2026-05-10"    # clamp al massimo


def test_validate_filter_canonicalizes_channel_case_insensitive():
    out = validate_filter({"channel": "twitter"}, ["TWITTER"], None, None,
                          {"from": None, "to": None, "channel": None})
    assert out["channel"] == "TWITTER"


def test_validate_filter_falls_back_when_extraction_empty():
    out = validate_filter({"from": None, "to": None, "channel": None}, ["X"], None, None,
                          {"from": "2026-05-01", "to": None, "channel": "X"})
    assert out == {"from": "2026-05-01", "to": None, "channel": "X"}


def _seed(db_engine, with_data=True):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        if with_data:
            s.add(Mention(project_id=p.id, text="ciao", channel="TWITTER", sentiment=1.0,
                          published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_ask_returns_answer_and_used_filter(client, db_engine):
    pid = _seed(db_engine)
    r = client.post(f"/projects/{pid}/ask", json={"question": "qual è il sentiment?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "risposta fake"   # dal FakeAskGenerator del conftest
    assert "used_filter" in body and "caveats" in body


def test_ask_empty_slice_short_circuits(client, db_engine):
    pid = _seed(db_engine, with_data=False)  # progetto senza mention
    body = client.post(f"/projects/{pid}/ask", json={"question": "qualcosa"}).json()
    assert body["answer"].startswith("Nessun dato")   # corto-circuito, niente "risposta fake"


def test_ask_unknown_model_returns_502(client, db_engine):
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed(db_engine)

    class _Raising:
        def extract_filter(self, *a, **k):
            raise RuntimeError("no key")
        def answer(self, *a, **k):
            raise RuntimeError("no key")

    app.dependency_overrides[get_ask_generator] = lambda: _Raising()
    try:
        r = client.post(f"/projects/{pid}/ask?model=foo/unknown", json={"question": "x"})
        assert r.status_code == 502
    finally:
        from app.ai.ask import FakeAskGenerator
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
```

- [ ] **Step 2: Add the conftest override (so the API tests can run)**

In `backend/tests/conftest.py`, add the imports near the others:
```python
from app.ai.ask import FakeAskGenerator
from app.api.ask import get_ask_generator
```
and inside the `client` fixture, after the theme override:
```python
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_api.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.api.ask'` (the conftest import fails — expected at this step, fixed in Step 4).

- [ ] **Step 4: Implement `app/api/ask.py`**

`backend/app/api/ask.py`:
```python
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.ai.ask import AskGenerator, LiteLLMAskGenerator, build_qa_context
from app.api.analytics import _fetch_rows, _get_or_seed_config, _require_project
from app.api.themes import _latest_taxonomy
from app.db import get_db
from app.models import Mention

router = APIRouter(tags=["ask"])


class AskRequest(BaseModel):
    question: str
    model: str | None = None


def get_ask_generator() -> AskGenerator:
    return LiteLLMAskGenerator()


def _clamp_date(value: object, date_min: str | None, date_max: str | None) -> str | None:
    if not value:
        return None
    try:
        s = date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None
    if date_min and s < date_min[:10]:
        s = date_min[:10]
    if date_max and s > date_max[:10]:
        s = date_max[:10]
    return s


def validate_filter(raw: dict, channels: list[str], date_min: str | None,
                    date_max: str | None, fallback: dict) -> dict:
    ch = raw.get("channel")
    channel = next((c for c in channels if c and c.lower() == str(ch).lower()), None) if ch else None
    frm = _clamp_date(raw.get("from"), date_min, date_max)
    to = _clamp_date(raw.get("to"), date_min, date_max)
    if frm and to and frm > to:
        frm, to = None, None
    if frm is None and to is None and channel is None:
        return {"from": fallback.get("from"), "to": fallback.get("to"), "channel": fallback.get("channel")}
    return {"from": frm, "to": to, "channel": channel}


def _project_channels(db: Session, project_id: int) -> list[str]:
    rows = db.execute(
        select(distinct(Mention.channel)).where(Mention.project_id == project_id, Mention.channel.is_not(None))
    ).all()
    return [r[0] for r in rows if r[0]]


def _date_range(db: Session, project_id: int) -> tuple[str | None, str | None]:
    r = db.execute(
        select(func.min(Mention.published_at), func.max(Mention.published_at)).where(Mention.project_id == project_id)
    ).first()
    mn = r[0].isoformat() if r and r[0] else None
    mx = r[1].isoformat() if r and r[1] else None
    return mn, mx


@router.post("/projects/{project_id}/ask")
def ask(
    project_id: int,
    payload: AskRequest,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: AskGenerator = Depends(get_ask_generator),
) -> dict:
    _require_project(db, project_id)
    channels = _project_channels(db, project_id)
    date_min, date_max = _date_range(db, project_id)
    try:
        raw = generator.extract_filter(payload.question, channels, date_min, date_max, model=payload.model)
    except Exception:
        raise HTTPException(status_code=502, detail="Estrazione filtro non riuscita (LLM non disponibile o errore).")
    used = validate_filter(raw, channels, date_min, date_max, {"from": frm, "to": to, "channel": channel})
    rows = _fetch_rows(db, project_id, used["from"], used["to"], used["channel"])
    if not rows:
        return {"answer": "Nessun dato per il periodo/filtro selezionato.", "used_filter": used,
                "caveats": ["Nessuna mention nel periodo/canale richiesto."]}
    config = _get_or_seed_config(db, project_id).config
    tax_row = _latest_taxonomy(db, project_id)
    ctx = build_qa_context(rows, config, tax_row.themes if tax_row else None)
    try:
        answer = generator.answer(payload.question, ctx, model=payload.model)
    except Exception:
        raise HTTPException(status_code=502, detail="Risposta non riuscita (LLM non disponibile o errore).")
    return {"answer": answer, "used_filter": used, "caveats": []}
```

- [ ] **Step 5: Register the router**

In `backend/app/main.py`:
```python
from app.api import projects, ingest, mentions, schema, analytics, output, themes, ask
```
and after `app.include_router(themes.router)`:
```python
app.include_router(ask.router)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_api.py -v`
Expected: PASS (6 tests).

- [ ] **Step 7: Run the full backend suite (no regressions)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/ask.py backend/app/main.py backend/tests/conftest.py backend/tests/test_ask_api.py
git commit -m "feat(ask): endpoint POST /ask (validate_filter + estrazione/risposta + router)"
```

---

## Task 4: Frontend — client + sezione "Chiedi ai dati"

**Files:**
- Modify: `frontend/src/api.ts` (+ `frontend/src/api.test.ts`)
- Modify: `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/components/ask/AskPanel.tsx`

**Interfaces:**
- Consumes: backend `POST /ask` (Task 3); `useModelSelect`/`ModelSelect`/`ModelCustomInput` (`@/components/ai/ModelSelect`); `Card`/`Button` (`@/components/ui`).
- Produces: `AskResult`, `askData`, `Section` += `"ask"`, `AskPanel`.

- [ ] **Step 1: Write the failing test (api client)**

Append to `frontend/src/api.test.ts`:
```typescript
import { askData } from "./api";

test("askData POSTs the question and filters", async () => {
  const fake = { answer: "ok", used_filter: { from: null, to: null, channel: "x" }, caveats: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await askData(6, "che sentiment?", "openai/gpt-4o", { channel: "x" });
  expect(out.answer).toBe("ok");
  expect(spy).toHaveBeenCalledWith("/api/projects/6/ask?channel=x", expect.objectContaining({ method: "POST" }));
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — `askData` not exported.

- [ ] **Step 3: Add `AskResult` + `askData` to `api.ts`**

In `frontend/src/api.ts`, append (near the AI section):
```typescript
export interface AskResult {
  answer: string;
  used_filter: { from: string | null; to: string | null; channel: string | null };
  caveats: string[];
}

export async function askData(projectId: number, question: string, model?: string, filters: AnalyticsFilters = {}): Promise<AskResult> {
  const r = await fetch(`${BASE}/projects/${projectId}/ask${qs(filters)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, model: model ?? null }),
  });
  if (!r.ok) throw new Error(`askData failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Add the nav section**

In `frontend/src/components/layout/Sidebar.tsx`:
```typescript
import { BarChart3, Database, FileText, MessageCircleQuestion, Tags } from "lucide-react";
```
```typescript
export type Section = "dati" | "dashboard" | "temi" | "ask" | "report";

const NAV: { id: Section; label: string; icon: typeof Database }[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "temi", label: "Temi", icon: Tags },
  { id: "ask", label: "Chiedi ai dati", icon: MessageCircleQuestion },
  { id: "report", label: "Report", icon: FileText },
];
```
(If `MessageCircleQuestion` is not exported by the installed lucide-react version and the build fails, use `MessagesSquare` instead.)

- [ ] **Step 6: Create `AskPanel.tsx`**

`frontend/src/components/ask/AskPanel.tsx`:
```tsx
import { useState } from "react";
import { AnalyticsFilters, AskResult, askData } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ModelCustomInput, ModelSelect, useModelSelect } from "@/components/ai/ModelSelect";

const EXAMPLES = [
  "Qual è il sentiment per canale?",
  "Quali sono gli autori più negativi?",
  "Com'è andato il volume nel periodo?",
];

export function AskPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const { models, model, setModel, custom, setCustom, chosenModel } = useModelSelect();
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(q?: string) {
    const text = (q ?? question).trim();
    if (!text) return;
    if (q) setQuestion(q);
    setError(null);
    setLoading(true);
    setResult(null);
    try {
      setResult(await askData(projectId, text, chosenModel || undefined, filters));
    } catch {
      setError("Risposta non riuscita (LLM non disponibile o nessuna chiave provider).");
    } finally {
      setLoading(false);
    }
  }

  const uf = result?.used_filter;
  const filterChip = uf && (uf.from || uf.to || uf.channel)
    ? "Risposta per: " + [uf.from && uf.to ? `${uf.from} – ${uf.to}` : uf.from || uf.to, uf.channel].filter(Boolean).join(" · ")
    : null;

  return (
    <div className="space-y-4">
      <Card><CardContent className="space-y-3 p-4">
        <textarea
          className="min-h-[72px] w-full rounded-md border border-input bg-background p-2 text-sm"
          placeholder="Fai una domanda sui dati… (es. 'quali temi sono cresciuti nel periodo?')"
          value={question} onChange={(e) => setQuestion(e.target.value)} />
        <div className="flex items-center justify-between gap-2">
          <ModelSelect models={models} model={model} onModel={setModel} />
          <Button onClick={() => run()} disabled={loading || !question.trim()} size="sm">{loading ? "Penso…" : "Chiedi"}</Button>
        </div>
        <ModelCustomInput model={model} custom={custom} onCustom={setCustom} />
      </CardContent></Card>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {!result && !loading && !error && (
        <Card><CardContent className="space-y-2 p-4">
          <p className="text-sm text-muted-foreground">Prova una domanda:</p>
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button key={ex} onClick={() => run(ex)}
                className="rounded-full border border-border px-3 py-1 text-xs hover:bg-muted">{ex}</button>
            ))}
          </div>
        </CardContent></Card>
      )}

      {result && (
        <Card><CardContent className="space-y-2 p-4">
          {filterChip && <div className="text-xs text-muted-foreground">{filterChip}</div>}
          <p className="whitespace-pre-wrap text-sm">{result.answer}</p>
          {result.caveats.length > 0 && <p className="text-xs text-amber-700">Note: {result.caveats.join(" · ")}</p>}
        </CardContent></Card>
      )}
    </div>
  );
}
```

- [ ] **Step 7: Wire the section into `App.tsx`**

In `frontend/src/App.tsx`, add the import:
```typescript
import { AskPanel } from "@/components/ask/AskPanel";
```
extend `TITLES`:
```typescript
const TITLES: Record<Section, string> = { dati: "Dati", dashboard: "Dashboard", temi: "Temi", ask: "Chiedi ai dati", report: "Report" };
```
and add the branch (between `temi` and the `report` fallback):
```tsx
        ) : section === "temi" ? (
          <ThemesPanel projectId={projectId} filters={filters} />
        ) : section === "ask" ? (
          <AskPanel projectId={projectId} filters={filters} />
        ) : (
          <Report projectId={projectId} filters={filters} onFilters={setFilters} channels={[]} />
        )}
```

- [ ] **Step 8: Typecheck + build + full frontend tests**

Run: `cd frontend && npx tsc --noEmit && npm test && npm run build`
Expected: no TS errors; all vitest pass; build clean.

- [ ] **Step 9: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/layout/Sidebar.tsx frontend/src/App.tsx frontend/src/components/ask/
git commit -m "feat(ask): sezione 'Chiedi ai dati' (AskPanel + client askData + nav)"
```

---

## Task 5 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend tests + build** — Run: `cd frontend && npm test && npm run build` → all pass; build clean.

---

## Task 6 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica: `docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`. (Il container verify è senza chiavi LLM → `/ask` darà 502; questo verifica almeno il path d'errore.)
- [ ] **Step 2:** API: `curl -s -X POST "http://localhost:8001/projects/3/ask" -H 'Content-Type: application/json' -d '{"question":"qual è il sentiment per canale?"}'` → atteso 502 (keyless) con il messaggio d'errore gestito. Per una risposta reale serve una chiave provider in `.env` del container.
- [ ] **Step 3:** Browser (frontend :5199) → progetto "test" → sezione **"Chiedi ai dati"**: empty-state con domande d'esempio; cliccando una domanda parte la richiesta; con LLM keyless si vede il messaggio d'errore gestito (non un crash). Screenshot della sezione.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 flusso a 2 passaggi LLM + validazione + ricalcolo → Task 2 (generatore) + Task 3 (endpoint). ✓
- §3 `build_qa_context` ricco/cap → Task 1. ✓
- §3 `AskGenerator` (Protocol/LiteLLM/Fake/coercizione) → Task 2. ✓
- §3 endpoint + `validate_filter` + helper canali/date + router + conftest → Task 3. ✓
- §4 sezione "Chiedi ai dati" + AskPanel + ModelSelect + api → Task 4. ✓
- §5 testing (build_qa_context, coerce_filter, validate_filter, endpoint incl. 502/empty/short-circuit) → Task 1/2/3 + Task 5/6. ✓
- §6 anti-allucinazione (filtro validato, numeri dai nostri calcoli, prompt vincolato, used_filter mostrato) → Task 2 (prompt) + Task 3 (validate) + Task 4 (chip). ✓

**Placeholder scan:** nessun TBD/TODO; codice/comandi concreti in ogni step. ✓

**Type consistency:** `build_qa_context(rows, config, taxonomy=None) -> dict` (Task 1) usato in Task 3; `extract_filter(...)->dict`/`answer(...)->str` (Task 2) usati in Task 3; `validate_filter(raw, channels, date_min, date_max, fallback)->dict` (Task 3) coerente coi test; `AskResult{answer,used_filter{from,to,channel},caveats}` (Task 4) ↔ risposta endpoint (Task 3); `askData(projectId, question, model?, filters?)` (Task 4) ↔ `POST /ask` body `{question,model}` + query filtri (Task 3). ✓

**Nota lucide:** `MessageCircleQuestion` — se la versione installata non lo esporta e il build fallisce, sostituire con `MessagesSquare` (Step 5 lo annota).

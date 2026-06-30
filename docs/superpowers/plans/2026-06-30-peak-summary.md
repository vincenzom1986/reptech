# "Cosa si dice nel picco" (sintesi LLM lazy) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere, on-demand, una mini-sintesi LLM (1-2 frasi) che spiega di cosa parlano le conversazioni di un picco/estremo, nel pannello Dashboard "Volume nel tempo · picchi rilevati".

**Architecture:** Generatore LLM dedicato (LiteLLM + Fake + DI come `InsightGenerator`); endpoint lazy `GET /projects/{id}/analytics/peak-summary` che riusa i fetch esistenti (`_summary_where`/`_peak_week_rows`/`_top_theme`) via un nuovo helper pubblico `peak_context`; bottone "Cosa si dice" nelle card di `VolumePeaks`. Nessuna nuova aggregazione con parità pure/SQL.

**Tech Stack:** FastAPI, SQLAlchemy, LiteLLM, React+TS+Vite, vitest.

## Global Constraints
- Nessuna chiamata LLM reale nei test: `FakePeakSummaryGenerator` via override DI (come `get_insight_generator`).
- `complete()` prende `messages: list[dict]` (formato chat), `*`, `model`, `db`, `org_id` → il generatore costruisce i messaggi.
- Rispettare i filtri globali del summary: `_summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)` (NB: niente `sentiment`).
- Datetime serializzati naive (no `+00:00`) — `_peak_week_rows` già lo garantisce.
- Errore del layer LLM → `HTTPException(502)` (come `/insight`); `week_start` non ISO → 422; progetto cross-org → 404 (via `_require_project`).
- **Smoke Postgres reale obbligatorio** per i test che toccano il DB (la CI lo fa, ma fare anche lo smoke locale su throwaway :5544 pre-merge — MAI il DB reale).
- Backend test: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run`.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ai/peak_summary.py` (NUOVO) — generatore (Protocol + LiteLLM + Fake + getter).
- `backend/app/metrics/sql_summary.py` — aggiunge `peak_context(...)` pubblico.
- `backend/app/api/analytics.py` — endpoint `GET .../analytics/peak-summary`.
- `backend/tests/test_peak_summary_api.py` (NUOVO) — test endpoint + peak_context.
- `backend/tests/test_peak_summary_gen.py` (NUOVO) — test generatore.
- `frontend/src/api.ts` — `PeakSummary` + `fetchPeakSummary`.
- `frontend/src/components/dashboard/VolumePeaks.tsx` — props + bottone.
- `frontend/src/components/dashboard/Dashboard.tsx` — passa `projectId`+`filters`.
- `frontend/src/components/dashboard/VolumePeaks.test.tsx` (NUOVO) — vitest.

---

### Task 1: Generatore sintesi picco (backend)

**Files:**
- Create: `backend/app/ai/peak_summary.py`
- Test: `backend/tests/test_peak_summary_gen.py`

**Interfaces:**
- Produces: `PeakSummaryGenerator` (Protocol) con `generate(*, theme: str|None, mentions: list[dict], model: str|None=None, db=None, org_id=None) -> str`; `LiteLLMPeakSummaryGenerator`; `FakePeakSummaryGenerator`; `get_peak_summary_generator() -> PeakSummaryGenerator`.

- [ ] **Step 1: Test del generatore (Fake + costruzione messaggi)** — crea `backend/tests/test_peak_summary_gen.py`:
```python
from app.ai.peak_summary import (
    FakePeakSummaryGenerator, LiteLLMPeakSummaryGenerator, _build_messages,
)


def test_fake_is_deterministic_and_reflects_input():
    g = FakePeakSummaryGenerator()
    out = g.generate(theme="Colazione", mentions=[{"text": "a"}, {"text": "b"}])
    assert "Colazione" in out and "2" in out


def test_build_messages_dedups_and_caps_and_truncates():
    mentions = [{"text": "Stesso testo identico"}] * 5 + [{"text": "x" * 1000}]
    msgs = _build_messages("Tema", mentions)
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    user = msgs[1]["content"]
    # dedup: il testo ripetuto compare una volta sola
    assert user.count("Stesso testo identico") == 1
    # troncamento: nessuna riga oltre ~400 char di testo
    assert ("x" * 1000) not in user and ("x" * 400) in user
    assert "Tema" in user


def test_litellm_generator_calls_complete(monkeypatch):
    captured = {}
    def fake_complete(messages, *, model=None, db=None, org_id=None, **kw):
        captured["messages"] = messages
        captured["model"] = model
        return "  Si parla di colazione.  "
    monkeypatch.setattr("app.ai.peak_summary.complete", fake_complete)
    g = LiteLLMPeakSummaryGenerator()
    out = g.generate(theme="Colazione", mentions=[{"text": "buona colazione"}], model="x/y")
    assert out == "Si parla di colazione."  # strip applicato
    assert captured["model"] == "x/y"
    assert captured["messages"][0]["role"] == "system"


def test_empty_mentions_still_builds_valid_messages():
    msgs = _build_messages(None, [])
    assert len(msgs) == 2 and msgs[1]["role"] == "user"
```

- [ ] **Step 2: Esegui i test → falliscono (modulo assente)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_gen.py -q`
Expected: FAIL (ModuleNotFoundError `app.ai.peak_summary`).

- [ ] **Step 3: Implementa il generatore** — crea `backend/app/ai/peak_summary.py`:
```python
from typing import Protocol

from app.config import settings
from app.ingest.ai.llm import complete

_MAX_SAMPLE = 60      # numero massimo di testi nel prompt
_MAX_TEXT_CHARS = 400  # troncamento per singolo testo


class PeakSummaryGenerator(Protocol):
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None) -> str: ...


def _build_messages(theme: str | None, mentions: list[dict]) -> list[dict]:
    seen: set[str] = set()
    texts: list[str] = []
    for m in mentions:
        t = (m.get("text") or "").strip()
        if not t:
            continue
        key = t[:120].lower()
        if key in seen:
            continue
        seen.add(key)
        texts.append(t[:_MAX_TEXT_CHARS])
        if len(texts) >= _MAX_SAMPLE:
            break
    joined = "\n".join(f"- {t}" for t in texts)
    theme_line = f"Tema dominante: {theme}.\n" if theme else ""
    system = (
        "Sei un analista di social/web listening. Riassumi in italiano, in 1-2 frasi, "
        "DI COSA PARLANO le conversazioni di questa settimana di picco. "
        "Vai dritto al punto: niente preamboli, niente elenco, niente meta-commenti. "
        "Ignora spam e messaggi puramente promozionali. Massimo ~45 parole."
    )
    user = f"{theme_line}Esempi di messaggi (campione):\n{joined}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class LiteLLMPeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None) -> str:
        messages = _build_messages(theme, mentions)
        out = complete(messages, model=model or settings.llm_model, db=db, org_id=org_id)
        return (out or "").strip()


class FakePeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None) -> str:
        return f"[fake] Sintesi del picco · tema={theme} · n={len(mentions)}"


def get_peak_summary_generator() -> PeakSummaryGenerator:
    return LiteLLMPeakSummaryGenerator()
```

- [ ] **Step 4: Esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_gen.py -q`
Expected: PASS (4 test).

- [ ] **Step 5: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/ai/peak_summary.py backend/tests/test_peak_summary_gen.py
git commit -m "$(printf 'feat(peak-summary): generatore LLM sintesi picco (+Fake+DI)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Helper `peak_context` + endpoint `peak-summary` (backend)

**Files:**
- Modify: `backend/app/metrics/sql_summary.py` (aggiungi `peak_context`)
- Modify: `backend/app/api/analytics.py` (nuovo endpoint)
- Test: `backend/tests/test_peak_summary_api.py`

**Interfaces:**
- Consumes: `PeakSummaryGenerator`, `get_peak_summary_generator` (Task 1); `_summary_where`, `_peak_week_rows`, `_top_theme`, `_load_taxonomy`, `_week_end`, `_THEME_SAMPLE_CAP` (esistenti in sql_summary.py).
- Produces: `peak_context(db, project_id, week_start, frm, to, channel, exclude_spam=True, exclude_duplicates=True) -> tuple[str|None, list[dict]]` (tema dominante, righe campione della settimana; `(None, [])` se nessuna riga); endpoint `GET /projects/{id}/analytics/peak-summary` → `{week_start, theme, summary}`.

- [ ] **Step 1: Test endpoint + peak_context** — crea `backend/tests/test_peak_summary_api.py`. **Il setup ricalca `test_analytics_summary_api.py`**: crea un `Project(name=…, org_id=db_org_id)`, usa `p.id` (NON un id fisso), e crea `Mention(project_id=p.id, …)` SENZA `org_id` (lo scoping org è via Project). Prima di scrivere, apri `test_analytics_summary_api.py` e verifica i campi `Mention` obbligatori (es. il tipo di `sentiment`); se `sentiment` non è nullable, valorizzalo come fa quel file.
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention
from app.api.analytics import get_peak_summary_generator
from app.ai.peak_summary import FakePeakSummaryGenerator


class BoomGenerator:
    def generate(self, **kw):
        raise RuntimeError("LLM down")


class CountingFake:
    def __init__(self):
        self.calls = 0
    def generate(self, **kw):
        self.calls += 1
        return "[fake] ok"


def _seed(db_engine, db_org_id):
    """Crea un Project nella org del fixture + mention. Ritorna il project_id."""
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="PeakP", org_id=db_org_id)
        s.add(p)
        s.flush()
        # 3 mention nella settimana 2026-01-05..2026-01-11 (lun-dom)
        for i in range(3):
            s.add(Mention(project_id=p.id, text=f"colazione buona {i}", channel="twitter",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        # 1 mention fuori settimana (febbraio) e su altro canale
        s.add(Mention(project_id=p.id, text="altro tema febbraio", channel="news",
                      published_at=datetime(2026, 2, 7, 12, 0, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_peak_summary_ok(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 200
    body = r.json()
    assert body["week_start"] == "2026-01-05"
    # non tautologico: il Fake riporta n = mention DELLA settimana (3), non quella di febbraio
    assert "n=3" in body["summary"]
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_respects_channel_filter(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "channel": "news"})
    # nessuna mention 'news' in quella settimana → summary statico
    assert r.status_code == 200
    assert r.json()["summary"] == "Nessuna conversazione nel periodo."
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_empty_week_does_not_call_generator(client, db_engine, db_org_id):
    counting = CountingFake()
    app.dependency_overrides[get_peak_summary_generator] = lambda: counting
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2030-01-07"})
    assert r.status_code == 200
    assert r.json()["summary"] == "Nessuna conversazione nel periodo."
    assert counting.calls == 0  # nessuna chiamata LLM su settimana vuota
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_invalid_week_start_422(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "not-a-date"})
    assert r.status_code == 422


def test_peak_summary_generator_error_502(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: BoomGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 502
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_cross_org_404(client, db_engine, db_org_id):
    # progetto di un'ALTRA org → 404 (choke-point _require_project)
    S = sessionmaker(bind=db_engine)
    from app.models import Organization
    with S() as s:
        other = Organization(name="Other"); s.add(other); s.flush()
        p = Project(name="X", org_id=other.id); s.add(p); s.flush()
        other_pid = p.id
        s.commit()
    r = client.get(f"/projects/{other_pid}/analytics/peak-summary", params={"week_start": "2026-01-05"})
    assert r.status_code == 404


def test_peak_context_returns_theme_and_rows(db_engine, db_org_id):
    from app.metrics.sql_summary import peak_context
    pid = _seed(db_engine, db_org_id)
    S = sessionmaker(bind=db_engine)
    with S() as s:
        theme, rows = peak_context(s, pid, "2026-01-05", None, None, None)
        assert len(rows) == 3
        empty_theme, empty_rows = peak_context(s, pid, "2030-01-07", None, None, None)
        assert empty_rows == [] and empty_theme is None
```

- [ ] **Step 2: Esegui i test → falliscono (endpoint/peak_context assenti)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_api.py -q`
Expected: FAIL (ImportError `peak_context` / 404 endpoint mancante).

- [ ] **Step 3: Aggiungi `peak_context` a sql_summary.py** — in `backend/app/metrics/sql_summary.py`, dopo `_sentiment_extremes` (o vicino a `_weekly_extremes`), aggiungi:
```python
def peak_context(db: Session, project_id: int, week_start: str,
                 frm: str | None, to: str | None, channel: str | None,
                 exclude_spam: bool = True, exclude_duplicates: bool = True) -> tuple[str | None, list[dict]]:
    """Tema dominante + righe campione della settimana del picco (per la sintesi LLM).
    Riusa gli stessi filtri del summary. Ritorna (None, []) se nessuna riga."""
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)
    rows = _peak_week_rows(db, conds, week_start, _week_end(week_start), limit=_THEME_SAMPLE_CAP)
    if not rows:
        return None, []
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    return _top_theme(rows, taxonomy, name_by_id), rows
```

- [ ] **Step 4: Aggiungi l'endpoint a analytics.py** — in `backend/app/api/analytics.py`:
  - In testa, aggiungi gli import: `from datetime import date` (se assente) e
    `from app.ai.peak_summary import PeakSummaryGenerator, get_peak_summary_generator`
    e `from app.metrics.sql_summary import peak_context` (se non già importato un alias di sql_summary; usa l'import esplicito di `peak_context`).
  - Aggiungi l'endpoint (dopo `analytics_summary`):
```python
@router.get("/projects/{project_id}/analytics/peak-summary")
def peak_summary(
    project_id: int,
    week_start: str = Query(...),
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    model: str | None = Query(None),
    db: Session = Depends(get_db),
    generator: PeakSummaryGenerator = Depends(get_peak_summary_generator),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    try:
        date.fromisoformat(week_start)
    except ValueError:
        raise HTTPException(status_code=422, detail="week_start non valido (atteso YYYY-MM-DD).")
    theme, rows = peak_context(db, project_id, week_start, frm, to, channel,
                               exclude_spam, exclude_duplicates)
    if not rows:
        return {"week_start": week_start, "theme": None,
                "summary": "Nessuna conversazione nel periodo."}
    try:
        summary = generator.generate(theme=theme, mentions=rows, model=model,
                                     db=db, org_id=ctx.org_id)
    except Exception:
        raise HTTPException(status_code=502,
                            detail="Sintesi del picco non riuscita (LLM non disponibile o errore).")
    return {"week_start": week_start, "theme": theme, "summary": summary}
```

- [ ] **Step 5: Esegui i test (SQLite) → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_api.py -q`
Expected: PASS (6 test).

- [ ] **Step 6: Smoke su Postgres throwaway (MAI il DB reale)**
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest perl -e 'alarm 240; exec @ARGV' .venv/bin/python -m pytest tests/test_peak_summary_api.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (query `conds`+range datetime Postgres-safe). Se rosso → bug Postgres-only da fixare qui.

- [ ] **Step 7: Suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS (suite esistente + i nuovi test).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_peak_summary_api.py
git commit -m "$(printf 'feat(peak-summary): endpoint GET /analytics/peak-summary + helper peak_context\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 3: Frontend — bottone "Cosa si dice" (api + VolumePeaks + Dashboard)

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/dashboard/VolumePeaks.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Test: `frontend/src/api.test.ts` (estendi — il frontend NON ha jsdom/testing-library: i test sono di funzioni pure / api con `fetch` mockato; NIENTE component-test, sarebbe scope creep d'infrastruttura. Il comportamento del bottone è coperto da `npm run build` (tsc) + e2e live post-deploy.)

**Interfaces:**
- Consumes: endpoint `GET /projects/{id}/analytics/peak-summary` (Task 2); `qs(filters)`, `apiFetch`, `AnalyticsFilters` (esistenti in api.ts).
- Produces: `PeakSummary` type; `fetchPeakSummary(projectId, weekStart, filters?, model?) -> Promise<PeakSummary>`; `VolumePeaks` ora richiede props `projectId: number` e `filters: AnalyticsFilters`.

- [ ] **Step 1: api.ts — tipo + funzione** — in `frontend/src/api.ts` (vicino a `getWordCloud`):
```ts
export interface PeakSummary { week_start: string; theme: string | null; summary: string }

export async function fetchPeakSummary(
  projectId: number, weekStart: string, filters: AnalyticsFilters = {}, model?: string,
): Promise<PeakSummary> {
  const base = qs(filters); // "" oppure "?a=b&..."
  const sep = base ? "&" : "?";
  const extra = `week_start=${encodeURIComponent(weekStart)}` + (model ? `&model=${encodeURIComponent(model)}` : "");
  const r = await apiFetch(`/projects/${projectId}/analytics/peak-summary${base}${sep}${extra}`);
  if (!r.ok) throw new Error(`fetchPeakSummary failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 2: VolumePeaks.tsx — props + sub-componente bottone** — modifica `frontend/src/components/dashboard/VolumePeaks.tsx`:
  - Aggiorna la firma: `export function VolumePeaks({ data, peaks, extremes, projectId, filters }: { data: WeeklyPoint[]; peaks: Peak[]; extremes: WeeklyExtremes | null; projectId: number; filters: AnalyticsFilters })`.
  - Import: `import { useState } from "react";` e `import { AnalyticsFilters, PeakSummary, fetchPeakSummary, Peak, WeeklyExtremes, WeeklyPoint } from "@/api";`.
  - Aggiungi in fondo al file un sub-componente con stato locale (cache per la durata del mount; al cambio filtri le card si rimontano per `key=week_start`):
```tsx
function PeakSays({ projectId, weekStart, filters }: { projectId: number; weekStart: string; filters: AnalyticsFilters }) {
  const [state, setState] = useState<{ loading: boolean; text?: string; error?: boolean }>({ loading: false });
  function load() {
    if (state.loading || state.text || state.error) return; // cache: non richiamare
    setState({ loading: true });
    fetchPeakSummary(projectId, weekStart, filters)
      .then((r: PeakSummary) => setState({ loading: false, text: r.summary }))
      .catch(() => setState({ loading: false, error: true }));
  }
  if (state.text) return <div className="mt-1 text-xs text-foreground">{state.text}</div>;
  if (state.error) return <div className="mt-1 text-xs text-neg">Sintesi non disponibile</div>;
  return (
    <button type="button" onClick={load} disabled={state.loading}
      className="mt-1 text-xs font-medium text-primary hover:underline disabled:opacity-60">
      {state.loading ? "Sto leggendo…" : "Cosa si dice"}
    </button>
  );
}
```
  - Nelle card **estremi** (max e min), dopo la riga `Tema: …`, aggiungi `<PeakSays projectId={projectId} weekStart={extremes.max.week_start} filters={filters} />` (e `extremes.min.week_start` per il min).
  - Nelle card **picchi** (`peaks.map`), dopo `Tema del picco: …`, aggiungi `<PeakSays projectId={projectId} weekStart={p.week_start} filters={filters} />`.

- [ ] **Step 3: Dashboard.tsx — passa props** — in `frontend/src/components/dashboard/Dashboard.tsx` cambia la riga `<VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} />` in:
```tsx
<VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} projectId={projectId} filters={filters} />
```

- [ ] **Step 4: Test di `fetchPeakSummary`** — in `frontend/src/api.test.ts` aggiungi (stile dei test esistenti: mock di `globalThis.fetch`, asserzione URL con prefisso `/api`):
```ts
import { fetchPeakSummary } from "./api";

test("fetchPeakSummary GETs the peak-summary endpoint with week_start + filters", async () => {
  const fake = { week_start: "2026-01-05", theme: "Colazione", summary: "Si parla di colazione." };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await fetchPeakSummary(1, "2026-01-05", { channel: "x" });
  expect(out.summary).toBe("Si parla di colazione.");
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/1/analytics/peak-summary");
  expect(url).toContain("channel=x");
  expect(url).toContain("week_start=2026-01-05");
  expect(spy).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({ credentials: "include" }));
});

test("fetchPeakSummary works without filters (week_start uses ? separator) and forwards model", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-01-05", theme: null, summary: "ok" }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchPeakSummary(2, "2026-01-05", {}, "openai/gpt-4o");
  const url = spy.mock.calls[0][0] as string;
  expect(url).toContain("/api/projects/2/analytics/peak-summary?week_start=2026-01-05");
  expect(url).toContain("model=openai%2Fgpt-4o");
});
```

- [ ] **Step 5: Esegui vitest (intero) + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: tutti i test verdi (esistenti + i 2 nuovi) + build OK (tsc senza errori di tipo sulle nuove props `projectId`/`filters` di `VolumePeaks` e sul tipo `PeakSummary`).

- [ ] **Step 6: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/dashboard/VolumePeaks.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(peak-summary): bottone "Cosa si dice" nelle card picchi/estremi\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** generatore+Fake+DI → Task 1; endpoint lazy + filtri + edge/422/502/404 + peak_context → Task 2; fetchPeakSummary + bottone nelle card picchi/estremi + Dashboard wiring → Task 3. Rispetto filtri (`_summary_where`) → Task 2. Niente LLM nei test (Fake/override + monkeypatch complete) → Task 1/2. Smoke Postgres → Task 2 Step 6. Datetime naive (riusa `_peak_week_rows`) → Task 2. Rimandati (estremi-sentiment, cache DB, selettore modello UI, citazioni/keyword) NON in alcun task ✓.

**Placeholder scan:** codice completo per generatore, helper, endpoint, api, componente, test. L'unico NB residuo (Task 2 Step 1: verificare i campi obbligatori di `Mention` in `test_analytics_summary_api.py`, es. il tipo di `sentiment`) NON è un placeholder di logica — la logica è data per intero; è un controllo di conformità al modello dati locale (il `_seed` del piano crea già `Project`+usa `p.id` e omette `org_id` su `Mention`, coerente con i test analytics esistenti).

**Frontend testing:** allineato alla convenzione del progetto — i test frontend sono SOLO funzioni pure/`api` con `fetch` mockato (niente jsdom/testing-library). Quindi `fetchPeakSummary` è testato in `api.test.ts` (URL+parsing); il bottone `VolumePeaks` è coperto da `npm run build` (tsc) + e2e live post-deploy. NIENTE component-test (eviterebbe scope creep d'infrastruttura).

**Type consistency:** `generate(*, theme, mentions, model, db, org_id)` coerente tra Protocol/LiteLLM/Fake/endpoint; `peak_context(...) -> (theme, rows)` usato dall'endpoint; `PeakSummary{week_start,theme,summary}` coerente tra endpoint JSON, api.ts e componente; `fetchPeakSummary(projectId, weekStart, filters?, model?)` usato dal componente; nuove props `projectId`/`filters` passate da Dashboard.

**Rischio (404 nei test):** i test endpoint creano un `Project` nella org del fixture e usano `p.id` (come `test_analytics_summary_api.py`) → `_require_project` risolve, niente 404 spurio; il test cross-org crea un Project in un'ALTRA org per verificare il 404.

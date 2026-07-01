# "Cosa si dice" sugli estremi di sentiment — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere la sintesi LLM lazy "Cosa si dice" agli estremi di sentiment (settimana più positiva/negativa) con un prompt focalizzato sulla polarità (perché è estrema).

**Architecture:** L'endpoint `peak-summary` guadagna un `polarity` opzionale; `peak_context` filtra le mention alla polarità e `peak_summary._build_messages` usa un prompt variante. Frontend: `PeakSays` estratto in un componente riusabile (+ prop `polarity`) e aggiunto a `SentimentOverTime`.

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, pytest, vitest.

## Global Constraints
- **Retro-compat**: senza `polarity` tutto è identico (i picchi di volume in VolumePeaks restano invariati).
- `polarity ∈ {None, "positive", "negative"}`; valore diverso → 422. Soglie: positivo `sentiment > 0.33`, negativo `sentiment < -0.33` (come i bucket/estremi esistenti).
- Filtro polarità in `peak_context` in Python post-fetch (nessun SQL/GROUP BY nuovo). Se il filtrato è vuoto → `(None, [])` → summary statico (nessun LLM).
- LLM lazy on-demand; `Fake`+DI nei test; il default model è già org-aware.
- Frontend: `PeakSays` estratto e riusato da VolumePeaks (senza polarity) e SentimentOverTime (con polarity); NIENTE component-test (no jsdom) → `vitest`+`build`. Attenzione a `noUnusedLocals` (rimuovere gli import diventati inutilizzati in VolumePeaks).
- Nessuna migrazione, nessuna nuova dipendenza.
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`. Smoke Postgres non necessario.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ai/peak_summary.py` — prompt variante + `polarity` sui generator (Task 1).
- `backend/app/metrics/sql_summary.py` — `peak_context(..., polarity)` (Task 1).
- `backend/app/api/analytics.py` — endpoint `polarity` param (Task 1).
- `backend/tests/test_peak_summary_polarity.py` (new) (Task 1).
- `frontend/src/components/dashboard/PeakSays.tsx` (new), `VolumePeaks.tsx`, `SentimentOverTime.tsx`, `Dashboard.tsx`, `api.ts`, `api.test.ts` (Task 2).

---

### Task 1: backend — prompt variante + filtro polarità + endpoint + test

**Files:**
- Modify: `backend/app/ai/peak_summary.py`
- Modify: `backend/app/metrics/sql_summary.py` (`peak_context`)
- Modify: `backend/app/api/analytics.py` (`peak_summary` endpoint)
- Test: `backend/tests/test_peak_summary_polarity.py` (create)

**Interfaces:**
- Produces: `_build_messages(theme, mentions, polarity=None)`; `generate(..., polarity=None)` su Protocol/LiteLLM/Fake; `peak_context(..., polarity=None)`; endpoint param `polarity`.

- [ ] **Step 1: test** — crea `backend/tests/test_peak_summary_polarity.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.ai.peak_summary import _build_messages, FakePeakSummaryGenerator
from app.api.analytics import get_peak_summary_generator
from app.metrics.sql_summary import peak_context
from app.models import Project, Mention


def _seed(db_engine, org_id):
    # settimana 2026-01-05..11: 2 positive, 2 negative, 1 neutro
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="PS", org_id=org_id); s.add(p); s.flush()
        data = [("pos a", 0.8), ("pos b", 0.6), ("neg a", -0.7), ("neg b", -0.9), ("neu", 0.0)]
        for i, (t, sent) in enumerate(data):
            s.add(Mention(project_id=p.id, text=t, sentiment=sent, channel="tw",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_build_messages_polarity_variants():
    m = [{"text": "ciao"}]
    none = _build_messages(None, m)[0]["content"]
    neg = _build_messages(None, m, "negative")[0]["content"]
    pos = _build_messages(None, m, "positive")[0]["content"]
    assert "DI COSA PARLANO" in none
    assert "negativ" in neg.lower() and "critic" in neg.lower()
    assert "positiv" in pos.lower() and "apprezz" in pos.lower()
    assert none != neg and none != pos and neg != pos


def test_peak_context_filters_by_polarity(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        _, neg = peak_context(db, pid, "2026-01-05", None, None, None, polarity="negative")
        _, pos = peak_context(db, pid, "2026-01-05", None, None, None, polarity="positive")
        _, allrows = peak_context(db, pid, "2026-01-05", None, None, None)
    assert {r["text"] for r in neg} == {"neg a", "neg b"}
    assert {r["text"] for r in pos} == {"pos a", "pos b"}
    assert len(allrows) == 5


def test_peak_context_empty_polarity_returns_none(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        theme, rows = peak_context(db, pid, "2030-01-07", None, None, None, polarity="negative")
    assert theme is None and rows == []


def test_peak_summary_endpoint_polarity(client, db_engine, db_org_id):
    app.dependency_overrides[get_peak_summary_generator] = lambda: FakePeakSummaryGenerator()
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "polarity": "negative"})
    assert r.status_code == 200
    assert "polarity=negative" in r.json()["summary"]     # il Fake riflette la polarità
    app.dependency_overrides.pop(get_peak_summary_generator, None)


def test_peak_summary_endpoint_rejects_bad_polarity(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/peak-summary",
                   params={"week_start": "2026-01-05", "polarity": "meh"})
    assert r.status_code == 422
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_polarity.py -q`
Expected: FAIL — `_build_messages`/`peak_context`/`generate` non accettano `polarity`; l'endpoint non valida `polarity`.

- [ ] **Step 3: prompt variante** — sostituisci in `backend/app/ai/peak_summary.py` la funzione `_build_messages` e i 3 generator con:
```python
def _build_messages(theme: str | None, mentions: list[dict], polarity: str | None = None) -> list[dict]:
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
    _tail = ("Vai dritto al punto: niente preamboli, niente elenco, niente meta-commenti. "
             "Ignora spam e messaggi puramente promozionali. Massimo ~45 parole.")
    if polarity == "negative":
        system = ("Sei un analista di social/web listening. Spiega in italiano, in 1-2 frasi, "
                  "PERCHÉ questa è la settimana con più conversazioni negative: cosa criticano o "
                  "lamentano gli utenti. " + _tail)
    elif polarity == "positive":
        system = ("Sei un analista di social/web listening. Spiega in italiano, in 1-2 frasi, "
                  "PERCHÉ questa è la settimana con più conversazioni positive: cosa apprezzano o "
                  "lodano gli utenti. " + _tail)
    else:
        system = ("Sei un analista di social/web listening. Riassumi in italiano, in 1-2 frasi, "
                  "DI COSA PARLANO le conversazioni di questa settimana di picco. " + _tail)
    user = f"{theme_line}Esempi di messaggi (campione):\n{joined}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class LiteLLMPeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str:
        messages = _build_messages(theme, mentions, polarity)
        out = complete(messages, model=model, db=db, org_id=org_id)
        return (out or "").strip()


class FakePeakSummaryGenerator:
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str:
        return f"[fake] Sintesi del picco · tema={theme} · polarity={polarity} · n={len(mentions)}"
```
E aggiorna la firma del `Protocol` (in cima al file):
```python
class PeakSummaryGenerator(Protocol):
    def generate(self, *, theme: str | None, mentions: list[dict],
                 model: str | None = None, db=None, org_id=None, polarity: str | None = None) -> str: ...
```

- [ ] **Step 4: filtro polarità in `peak_context`** — in `backend/app/metrics/sql_summary.py`, sostituisci la firma e il corpo iniziale di `peak_context`:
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
```
con:
```python
def peak_context(db: Session, project_id: int, week_start: str,
                 frm: str | None, to: str | None, channel: str | None,
                 exclude_spam: bool = True, exclude_duplicates: bool = True,
                 polarity: str | None = None) -> tuple[str | None, list[dict]]:
    """Tema dominante + righe campione della settimana del picco (per la sintesi LLM).
    Riusa gli stessi filtri del summary. Con `polarity` filtra alle mention positive
    (sentiment>0.33) o negative (<-0.33). Ritorna (None, []) se nessuna riga."""
    conds = _summary_where(project_id, frm, to, channel, exclude_spam, exclude_duplicates)
    rows = _peak_week_rows(db, conds, week_start, _week_end(week_start), limit=_THEME_SAMPLE_CAP)
    if polarity == "positive":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] > 0.33]
    elif polarity == "negative":
        rows = [r for r in rows if r.get("sentiment") is not None and r["sentiment"] < -0.33]
    if not rows:
        return None, []
```
(Il resto della funzione — `_load_taxonomy` + `return _top_theme(rows, …), rows` — resta invariato.)

- [ ] **Step 5: endpoint `polarity`** — in `backend/app/api/analytics.py::peak_summary`:
  1. Aggiungi il parametro (dopo `model: str | None = Query(None),`):
```python
    polarity: str | None = Query(None),
```
  2. Dopo il blocco di validazione di `week_start` (subito prima della chiamata a `peak_context`), aggiungi:
```python
    if polarity not in (None, "positive", "negative"):
        raise HTTPException(status_code=422, detail="polarity deve essere 'positive' o 'negative'")
```
  3. Passa `polarity` a `peak_context` e a `generate`:
```python
    theme, rows = peak_context(db, project_id, week_start, frm, to, channel,
                               exclude_spam, exclude_duplicates, polarity=polarity)
```
```python
        summary = generator.generate(theme=theme, mentions=rows, model=model,
                                     db=db, org_id=ctx.org_id, polarity=polarity)
```

- [ ] **Step 6: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_peak_summary_polarity.py -q`
Expected: PASS (6 test).

- [ ] **Step 7: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS. I test peak-summary esistenti (`test_peak_summary_api.py`, `test_peak_summary_gen.py`) restano verdi (`polarity` default `None` → comportamento invariato).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/ai/peak_summary.py backend/app/metrics/sql_summary.py backend/app/api/analytics.py backend/tests/test_peak_summary_polarity.py
git commit -m "$(printf 'feat(peak-summary): prompt/context per polarita (estremi di sentiment)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: frontend — PeakSays riusabile + bottoni in SentimentOverTime

**Files:**
- Create: `frontend/src/components/dashboard/PeakSays.tsx`
- Modify: `frontend/src/components/dashboard/VolumePeaks.tsx`
- Modify: `frontend/src/api.ts` (`fetchPeakSummary`)
- Modify: `frontend/src/components/dashboard/SentimentOverTime.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Consumes: endpoint `?polarity=` (Task 1).
- Produces: `PeakSays({projectId, weekStart, filters, polarity?})`; `fetchPeakSummary(projectId, weekStart, filters?, model?, polarity?)`.

- [ ] **Step 1: test** — APPENDI a `frontend/src/api.test.ts` (`fetchPeakSummary` è già importato):
```ts
test("fetchPeakSummary includes polarity when provided", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ week_start: "2026-01-05", theme: null, summary: "ok" }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchPeakSummary(3, "2026-01-05", {}, undefined, "negative");
  expect(spy.mock.calls[0][0] as string).toContain("polarity=negative");
});
```

- [ ] **Step 2: esegui → fallisce**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: FAIL (il 5° arg `polarity` non è gestito → URL senza `polarity=negative`).

- [ ] **Step 3: `fetchPeakSummary` polarity** — in `frontend/src/api.ts`, sostituisci `fetchPeakSummary` con:
```ts
export async function fetchPeakSummary(
  projectId: number, weekStart: string, filters: AnalyticsFilters = {}, model?: string,
  polarity?: "positive" | "negative",
): Promise<PeakSummary> {
  const base = qs(filters); // "" oppure "?a=b&..."
  const sep = base ? "&" : "?";
  const extra = `week_start=${encodeURIComponent(weekStart)}`
    + (model ? `&model=${encodeURIComponent(model)}` : "")
    + (polarity ? `&polarity=${polarity}` : "");
  const r = await apiFetch(`/projects/${projectId}/analytics/peak-summary${base}${sep}${extra}`);
  if (!r.ok) throw new Error(`fetchPeakSummary failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: esegui → passa**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: estrai `PeakSays`** — crea `frontend/src/components/dashboard/PeakSays.tsx`:
```tsx
import { useState } from "react";
import { AnalyticsFilters, PeakSummary, fetchPeakSummary } from "@/api";

export function PeakSays({ projectId, weekStart, filters, polarity }: {
  projectId: number; weekStart: string; filters: AnalyticsFilters; polarity?: "positive" | "negative";
}) {
  const [state, setState] = useState<{ loading: boolean; text?: string; error?: boolean }>({ loading: false });
  function load() {
    if (state.loading || state.text || state.error) return; // cache: non richiamare
    setState({ loading: true });
    fetchPeakSummary(projectId, weekStart, filters, undefined, polarity)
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

- [ ] **Step 6: VolumePeaks usa il PeakSays estratto** — in `frontend/src/components/dashboard/VolumePeaks.tsx`:
  1. Riga 1 `import { useState } from "react";` → RIMUOVI (non più usato).
  2. Riga 3: `import { AnalyticsFilters, PeakSummary, Peak, WeeklyExtremes, WeeklyPoint, fetchPeakSummary } from "@/api";` → `import { AnalyticsFilters, Peak, WeeklyExtremes, WeeklyPoint } from "@/api";` (rimuove `PeakSummary`, `fetchPeakSummary`).
  3. Aggiungi l'import del componente (accanto agli altri import locali): `import { PeakSays } from "./PeakSays";`.
  4. RIMUOVI l'intera definizione locale `function PeakSays(...) { ... }` in fondo al file (il blocco `function PeakSays({ projectId, weekStart, filters }: …) { … }`). Gli usi di `<PeakSays .../>` nel JSX restano invariati.

- [ ] **Step 7: bottoni in `SentimentOverTime`** — in `frontend/src/components/dashboard/SentimentOverTime.tsx`:
  1. Import: aggiungi `AnalyticsFilters` e `PeakSays`:
```tsx
import { AnalyticsFilters, SentimentExtremes, SentimentWeekPoint } from "@/api";
import { PeakSays } from "./PeakSays";
```
  2. Firma: `export function SentimentOverTime({ data, extremes, projectId, filters }: { data: SentimentWeekPoint[]; extremes: SentimentExtremes | null; projectId: number; filters: AnalyticsFilters }) {`
  3. Subito DOPO `</ResponsiveContainer>` (e prima di `</CardContent>`), inserisci:
```tsx
        {extremes && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <div className="rounded-lg border border-border p-3">
              <div className="text-xs font-medium text-pos">▲ Più positiva · {extremes.positive.week_start}</div>
              {extremes.positive.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.positive.theme}</span></div>}
              <PeakSays projectId={projectId} weekStart={extremes.positive.week_start} filters={filters} polarity="positive" />
            </div>
            <div className="rounded-lg border border-border p-3">
              <div className="text-xs font-medium text-neg">▼ Più negativa · {extremes.negative.week_start}</div>
              {extremes.negative.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.negative.theme}</span></div>}
              <PeakSays projectId={projectId} weekStart={extremes.negative.week_start} filters={filters} polarity="negative" />
            </div>
          </div>
        )}
```

- [ ] **Step 8: Dashboard passa le props** — in `frontend/src/components/dashboard/Dashboard.tsx`, sostituisci:
```tsx
        <SentimentOverTime data={summary.sentiment_over_time} extremes={summary.sentiment_extremes} />
```
con:
```tsx
        <SentimentOverTime data={summary.sentiment_over_time} extremes={summary.sentiment_extremes} projectId={projectId} filters={filters} />
```

- [ ] **Step 9: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test verdi + build OK (tsc: `PeakSays` estratto tipato, `fetchPeakSummary` 5° arg, props `SentimentOverTime`; nessun import inutilizzato in VolumePeaks → `noUnusedLocals` ok).

- [ ] **Step 10: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/components/dashboard/PeakSays.tsx frontend/src/components/dashboard/VolumePeaks.tsx frontend/src/components/dashboard/SentimentOverTime.tsx frontend/src/components/dashboard/Dashboard.tsx frontend/src/api.ts frontend/src/api.test.ts
git commit -m "$(printf 'feat(dashboard): Cosa-si-dice sugli estremi di sentiment (PeakSays riusabile)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** prompt variante → Task 1 Step 3; filtro polarità → Step 4; endpoint param+validazione → Step 5; PeakSays estratto → Task 2 Step 5-6; fetchPeakSummary polarity → Step 3; bottoni SentimentOverTime + props → Step 7-8. Retro-compat (senza polarity invariato) coperta da `test_peak_context_filters_by_polarity` (ramo senza polarity = 5 righe) e dai test peak-summary esistenti.

**Placeholder scan:** ogni step ha codice completo e comandi con output atteso. Nessun TBD.

**Type consistency:** `polarity: str|None` (backend) ↔ `"positive"|"negative"` (frontend); `generate(..., polarity=None)` su Protocol/LiteLLM/Fake coerente con la chiamata endpoint; `peak_context(..., polarity=None)` firma ↔ chiamata endpoint (`polarity=polarity`); `PeakSays({projectId,weekStart,filters,polarity?})` ↔ uso in VolumePeaks (senza polarity) e SentimentOverTime (con); `fetchPeakSummary(...,polarity?)` 5° arg.

**Rischi:** (a) parità: senza `polarity` peak_context/generate invariati → test peak-summary esistenti verdi. (b) `_top_theme` su righe filtrate → tema che traina la polarità (senza taxonomy → None/keyword, i test non lo vincolano). (c) filtro empty → `(None, [])` → summary statico (test dedicato). (d) frontend `noUnusedLocals`: rimossi `useState`/`PeakSummary`/`fetchPeakSummary` da VolumePeaks (ora nel componente estratto) → build pulita. (e) 422 su polarity invalido prima di qualsiasi LLM. (f) soglie 0.33 coerenti con i bucket/estremi (la settimana "più negativa" ha davvero righe <-0.33).

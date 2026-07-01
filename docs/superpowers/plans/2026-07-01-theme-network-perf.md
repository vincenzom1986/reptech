# Performance endpoint theme-network — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ridurre il tempo di `GET /analytics/theme-network` (~57s→~20-25s sull'apertura di default) con subnodes lazy + fetch snello + cache in-memory, output byte-identico.

**Architecture:** Tre leve parity-safe: (1) `theme_network(..., include_subnodes)` gated + param endpoint `subnodes` (default False) → l'apertura comune salta il rescan keyword; (2) `_fetch_rows(..., columns=…)` carica solo le 5 colonne servite dal grafo; (3) cache LRU in-memory (`app/metrics/graph_cache.py`) con chiave versionata per progetto/filtri/tassonomia/dati.

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, pytest (SQLite in-memory), vitest.

## Global Constraints
- **Parity-safe**: output byte-identico quando i subnodes sono richiesti; nodi/archi/stats invariati. Nessuna migrazione, nessun LLM, nessuna dipendenza nuova.
- `theme_network(rows, taxonomy, name_by_id, min_weight=1, include_subnodes=True)` — default `True` → test/chiamanti esistenti invariati.
- `_fetch_rows(..., columns=_MENTION_COLUMNS)` — default invariato per summary/insight/export/ask; theme-network passa `_NETWORK_COLUMNS = ("text","sentiment","reach","media_type","post_type")`.
- Endpoint: nuovo param `subnodes: bool = Query(False)`; cache key `(project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)` con `tax_ver=max(ProjectThemes.id per progetto)`, `data_ver=count(Mention.id per progetto)`. Ramo `needs_generation` INVARIATO (trascrivere verbatim).
- Cache: `app/metrics/graph_cache.py` OrderedDict+Lock, `_MAXSIZE=32`, `get/put/clear`.
- Frontend: `fetchThemeNetwork(projectId, filters={}, subnodes=false)`; ThemeNetwork.tsx refetch al 1° toggle ON; zoom/pan/tooltip/layout invariati. NIENTE component-test (no jsdom).
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`.
- Smoke Postgres consigliato (tocca `_fetch_rows` condiviso) ma non obbligatorio (nessun SQL/GROUP BY nuovo; solo `max`/`count`).
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/graph_cache.py` (NUOVO) — cache LRU (Task 1).
- `backend/app/metrics/themes.py` — `theme_network` gated (Task 2).
- `backend/app/api/analytics.py` — `_fetch_rows(columns=…)` + `_NETWORK_COLUMNS` + endpoint cache/subnodes (Task 2).
- `backend/tests/{test_graph_cache.py,test_theme_network_perf.py}` (Task 1/2).
- `frontend/src/api.ts` + `frontend/src/components/themes/ThemeNetwork.tsx` + `frontend/src/api.test.ts` (Task 3).

---

### Task 1: cache LRU `graph_cache` + test

**Files:**
- Create: `backend/app/metrics/graph_cache.py`
- Test: `backend/tests/test_graph_cache.py`

**Interfaces:**
- Produces: `get(key: tuple) -> dict | None`; `put(key: tuple, value: dict) -> None`; `clear() -> None`; `_MAXSIZE: int` (=32).

- [ ] **Step 1: test** — crea `backend/tests/test_graph_cache.py`:
```python
from app.metrics import graph_cache


def test_get_missing_returns_none():
    graph_cache.clear()
    assert graph_cache.get(("x",)) is None


def test_put_then_get():
    graph_cache.clear()
    graph_cache.put(("k",), {"v": 1})
    assert graph_cache.get(("k",)) == {"v": 1}


def test_distinct_keys_isolated():
    graph_cache.clear()
    graph_cache.put(("a",), {"v": "a"})
    graph_cache.put(("b",), {"v": "b"})
    assert graph_cache.get(("a",)) == {"v": "a"}
    assert graph_cache.get(("b",)) == {"v": "b"}


def test_lru_eviction_beyond_maxsize():
    graph_cache.clear()
    for i in range(graph_cache._MAXSIZE + 5):
        graph_cache.put((i,), {"v": i})
    assert graph_cache.get((0,)) is None                       # le più vecchie evinte
    assert graph_cache.get((graph_cache._MAXSIZE + 4,)) == {"v": graph_cache._MAXSIZE + 4}


def test_get_protects_from_eviction():
    graph_cache.clear()
    for i in range(graph_cache._MAXSIZE):                       # riempie 0..maxsize-1
        graph_cache.put((i,), {"v": i})
    graph_cache.get((0,))                                       # tocca 0 → diventa più recente
    graph_cache.put(("new",), {"v": "new"})                    # sfora → evince (1), non (0)
    assert graph_cache.get((0,)) == {"v": 0}
    assert graph_cache.get((1,)) is None
```

- [ ] **Step 2: esegui → fallisce**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_graph_cache.py -q`
Expected: FAIL (ModuleNotFoundError: `app.metrics.graph_cache`).

- [ ] **Step 3: implementa** — crea `backend/app/metrics/graph_cache.py`:
```python
"""Cache LRU in-memory (per-processo) per risultati analitici costosi.

Zero rischio parity: memorizza l'output esatto; la chiave include versioni di
tassonomia/dati così ingest o rigenerazione temi la invalidano naturalmente.
"""
from __future__ import annotations

from collections import OrderedDict
from threading import Lock

_CACHE: "OrderedDict[tuple, dict]" = OrderedDict()
_LOCK = Lock()
_MAXSIZE = 32


def get(key: tuple) -> dict | None:
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    return None


def put(key: tuple, value: dict) -> None:
    with _LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > _MAXSIZE:
            _CACHE.popitem(last=False)


def clear() -> None:
    with _LOCK:
        _CACHE.clear()
```

- [ ] **Step 4: esegui → passa**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_graph_cache.py -q`
Expected: PASS (5 test).

- [ ] **Step 5: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/graph_cache.py backend/tests/test_graph_cache.py
git commit -m "$(printf 'feat(metrics): cache LRU in-memory graph_cache\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: backend — subnodes lazy + fetch snello + cache nell'endpoint

**Files:**
- Modify: `backend/app/metrics/themes.py` (`theme_network`)
- Modify: `backend/app/api/analytics.py` (`_fetch_rows`, `_NETWORK_COLUMNS`, endpoint)
- Test: `backend/tests/test_theme_network_perf.py` (create)

**Interfaces:**
- Consumes: `graph_cache.get/put/clear` (Task 1).
- Produces: `theme_network(rows, taxonomy, name_by_id, min_weight=1, include_subnodes=True)`; `_fetch_rows(..., columns=_MENTION_COLUMNS)`; `_NETWORK_COLUMNS`.

- [ ] **Step 1: test** — crea `backend/tests/test_theme_network_perf.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.metrics import graph_cache
from app.metrics.themes import theme_network
from app.models import Project, Mention, ProjectThemes
import app.api.analytics as analytics


def _seed(db_engine, org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="TN", org_id=org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, sample_size=2, model="fake", themes=[
            {"id": "colazione", "name": "Colazione", "description": "", "keywords": ["colazione", "latte"]},
            {"id": "prezzi", "name": "Prezzi", "description": "", "keywords": ["prezzo", "caro"]},
        ]))
        texts = ["colazione con latte", "prezzo caro della colazione", "latte fresco", "che prezzo!"]
        for i, t in enumerate(texts):
            s.add(Mention(project_id=p.id, text=t, channel="tw",
                          published_at=datetime(2026, 1, 7, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_default_open_has_no_subnodes(client, db_engine, db_org_id):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/theme-network").json()
    assert body["needs_generation"] is False
    assert body["nodes"]                      # nodi presenti
    assert body["subnodes"] == [] and body["subedges"] == []


def test_subnodes_param_populates(client, db_engine, db_org_id):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    body = client.get(f"/projects/{pid}/analytics/theme-network", params={"subnodes": "true"}).json()
    labels = {s["label"] for s in body["subnodes"]}
    assert "latte" in labels and "colazione" in labels      # sotto-nodi keyword reali
    assert body["subedges"]


def test_second_call_served_from_cache(client, db_engine, db_org_id, monkeypatch):
    graph_cache.clear()
    pid = _seed(db_engine, db_org_id)
    calls = {"n": 0}
    real = theme_network
    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)
    monkeypatch.setattr(analytics, "theme_network", counting)
    client.get(f"/projects/{pid}/analytics/theme-network")
    client.get(f"/projects/{pid}/analytics/theme-network")
    assert calls["n"] == 1                    # 2ª chiamata dalla cache


def test_include_subnodes_flag_pure():
    rows = [
        {"text": "colazione latte", "sentiment": 0.5, "reach": 10, "media_type": None, "post_type": None},
        {"text": "prezzo caro", "sentiment": -0.5, "reach": 5, "media_type": None, "post_type": None},
    ]
    tax = [
        {"id": "colazione", "name": "Colazione", "keywords": ["colazione", "latte"]},
        {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]},
    ]
    name_by_id = {"colazione": "Colazione", "prezzi": "Prezzi"}
    full = theme_network(rows, tax, name_by_id, 1, include_subnodes=True)
    lean = theme_network(rows, tax, name_by_id, 1, include_subnodes=False)
    assert full["nodes"] == lean["nodes"]
    assert full["edges"] == lean["edges"]
    assert full["stats"] == lean["stats"]
    assert lean["subnodes"] == [] and lean["subedges"] == []
    assert len(full["subnodes"]) > 0          # non tautologico
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network_perf.py -q`
Expected: FAIL — `test_default_open_has_no_subnodes` (oggi i subnodes ci sono sempre), `test_second_call_served_from_cache` (nessuna cache → 2 chiamate), `test_include_subnodes_flag_pure` (`include_subnodes` non esiste).

- [ ] **Step 3: `theme_network` gated** — in `backend/app/metrics/themes.py`:
  1. Firma (riga ~163): `def theme_network(rows: list[dict], taxonomy: list[dict], name_by_id: dict, min_weight: int = 1) -> dict:` → aggiungi `include_subnodes: bool = True`:
```python
def theme_network(rows: list[dict], taxonomy: list[dict], name_by_id: dict, min_weight: int = 1, include_subnodes: bool = True) -> dict:
```
  2. Il blocco subnodes (attualmente):
```python
    subnodes = []
    subedges = []
    for t in taxonomy:
        tid = t["id"]
        trows = by_theme.get(tid, [])
        if not trows:
            continue
        for kw in t.get("keywords", []):
            if not kw:
                continue
            pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)
            vol = sum(1 for r in trows if pat.search(r.get("text") or ""))
            if vol > 0:
                sid = f"{tid}::{kw}"
                subnodes.append({"id": sid, "theme_id": tid, "label": kw, "volume": vol})
                subedges.append({"source": tid, "target": sid})
    subnodes.sort(key=lambda s: (s["theme_id"], -s["volume"], s["label"]))
    return {"nodes": nodes, "edges": edges, "stats": stats, "subnodes": subnodes, "subedges": subedges}
```
diventa (avvolgi nel `if include_subnodes:`, indentando il loop e il sort; il `return` resta fuori):
```python
    subnodes = []
    subedges = []
    if include_subnodes:
        for t in taxonomy:
            tid = t["id"]
            trows = by_theme.get(tid, [])
            if not trows:
                continue
            for kw in t.get("keywords", []):
                if not kw:
                    continue
                pat = re.compile(r"(?<!\w)(?:%s)(?!\w)" % re.escape(kw), re.IGNORECASE | re.UNICODE)
                vol = sum(1 for r in trows if pat.search(r.get("text") or ""))
                if vol > 0:
                    sid = f"{tid}::{kw}"
                    subnodes.append({"id": sid, "theme_id": tid, "label": kw, "volume": vol})
                    subedges.append({"source": tid, "target": sid})
        subnodes.sort(key=lambda s: (s["theme_id"], -s["volume"], s["label"]))
    return {"nodes": nodes, "edges": edges, "stats": stats, "subnodes": subnodes, "subedges": subedges}
```

- [ ] **Step 4: `_fetch_rows` parametrizzato + `_NETWORK_COLUMNS`** — in `backend/app/api/analytics.py`:
  1. Import: `from sqlalchemy import select` → `from sqlalchemy import func, select`.
  2. Import: `from app.models import IndexConfig, Mention, Project` → `from app.models import IndexConfig, Mention, Project, ProjectThemes`.
  3. Import cache: aggiungi `from app.metrics import graph_cache` (accanto agli altri import `from app.metrics...`).
  4. Dopo la definizione di `_MENTION_COLUMNS` (riga ~25) aggiungi:
```python
# theme_network usa solo queste 5 colonne → fetch snello (evita di caricare le altre 18)
_NETWORK_COLUMNS = ("text", "sentiment", "reach", "media_type", "post_type")
```
  5. Firma `_fetch_rows` (riga ~92): aggiungi `columns=_MENTION_COLUMNS`:
```python
def _fetch_rows(db: Session, project_id: int, frm: str | None, to: str | None, channel: str | None, exclude_spam: bool = True, exclude_duplicates: bool = True, columns: tuple = _MENTION_COLUMNS) -> list[dict]:
    cols = [getattr(Mention, c) for c in columns]
```
  6. Nel corpo, sostituisci `row = dict(zip(_MENTION_COLUMNS, record))` con `row = dict(zip(columns, record))` e rendi il fix datetime condizionale:
```python
    for record in db.execute(stmt):
        row = dict(zip(columns, record))
        if "published_at" in row and row["published_at"] is not None:
            dt = row["published_at"]
            # Strip tzinfo so isoformat() is always naive-UTC (no +00:00 suffix),
            # consistent across SQLite (returns naive) and Postgres (returns tz-aware UTC).
            if dt.tzinfo is not None:
                dt = dt.replace(tzinfo=None)
            row["published_at"] = dt.isoformat()
        rows.append(row)
    return rows
```

- [ ] **Step 5: endpoint con cache + subnodes** — sostituisci l'INTERO `analytics_theme_network` (righe ~151-171) con:
```python
@router.get("/projects/{project_id}/analytics/theme-network")
def analytics_theme_network(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    min_weight: int = Query(1, ge=1),
    subnodes: bool = Query(False),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {"nodes": [], "edges": [],
                "stats": {"classified": 0, "multi_theme": 0, "cross_theme_pct": 0.0, "isolated": []},
                "needs_generation": True}
    tax_ver = db.query(func.max(ProjectThemes.id)).filter(ProjectThemes.project_id == project_id).scalar()
    data_ver = db.query(func.count(Mention.id)).filter(Mention.project_id == project_id).scalar()
    key = (project_id, frm, to, channel, exclude_spam, exclude_duplicates, min_weight, subnodes, tax_ver, data_ver)
    cached = graph_cache.get(key)
    if cached is not None:
        return {**cached, "needs_generation": False}
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam,
                       exclude_duplicates=exclude_duplicates, columns=_NETWORK_COLUMNS)
    result = theme_network(rows, taxonomy, name_by_id, min_weight, include_subnodes=subnodes)
    graph_cache.put(key, result)
    return {**result, "needs_generation": False}
```

- [ ] **Step 6: esegui i nuovi test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network_perf.py -q`
Expected: PASS (4 test).

- [ ] **Step 7: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS. In particolare `tests/test_theme_network.py` esistente resta verde (`theme_network` default `include_subnodes=True`).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/themes.py backend/app/api/analytics.py backend/tests/test_theme_network_perf.py
git commit -m "$(printf 'perf(theme-network): subnodes lazy + fetch snello + cache endpoint\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 3: frontend — fetch con flag subnodes + refetch lazy al toggle

**Files:**
- Modify: `frontend/src/api.ts` (`fetchThemeNetwork`)
- Modify: `frontend/src/components/themes/ThemeNetwork.tsx`
- Test: `frontend/src/api.test.ts` (append)

**Interfaces:**
- Consumes: endpoint `?subnodes=1` (Task 2).
- Produces: `fetchThemeNetwork(projectId, filters?, subnodes?)`.

- [ ] **Step 1: test** — APPENDI a `frontend/src/api.test.ts`:
```ts
import { fetchThemeNetwork } from "./api";

test("fetchThemeNetwork omits subnodes by default and adds subnodes=1 when requested", async () => {
  const fake = { nodes: [], edges: [], stats: { classified: 0, multi_theme: 0, cross_theme_pct: 0, isolated: [] },
                 needs_generation: false, subnodes: [], subedges: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchThemeNetwork(9, {});
  expect(spy.mock.calls[0][0]).toBe("/api/projects/9/analytics/theme-network");
  await fetchThemeNetwork(9, {}, true);
  expect(spy.mock.calls[1][0]).toBe("/api/projects/9/analytics/theme-network?subnodes=1");
  await fetchThemeNetwork(9, { channel: "x" }, true);
  expect(spy.mock.calls[2][0]).toBe("/api/projects/9/analytics/theme-network?channel=x&subnodes=1");
});
```

- [ ] **Step 2: esegui → fallisce**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: FAIL (il 3° arg `subnodes` non è gestito → URL senza `subnodes=1`).

- [ ] **Step 3: `fetchThemeNetwork`** — in `frontend/src/api.ts`, sostituisci:
```ts
export async function fetchThemeNetwork(projectId: number, filters: AnalyticsFilters = {}): Promise<ThemeNetwork> {
  const r = await apiFetch(`/projects/${projectId}/analytics/theme-network${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchThemeNetwork failed: ${r.status}`);
  return r.json();
}
```
con:
```ts
export async function fetchThemeNetwork(projectId: number, filters: AnalyticsFilters = {}, subnodes = false): Promise<ThemeNetwork> {
  const base = qs(filters);
  const url = `/projects/${projectId}/analytics/theme-network${base}${subnodes ? `${base ? "&" : "?"}subnodes=1` : ""}`;
  const r = await apiFetch(url);
  if (!r.ok) throw new Error(`fetchThemeNetwork failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: esegui → passa**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: refetch lazy al toggle** — in `frontend/src/components/themes/ThemeNetwork.tsx`:
  1. Sotto gli stati esistenti (dopo `const [showSub, setShowSub] = useState(false);`) aggiungi:
```tsx
  const [subLoaded, setSubLoaded] = useState(false);
  const [subLoading, setSubLoading] = useState(false);

  function onToggleSub(checked: boolean) {
    setShowSub(checked);
    if (checked && !subLoaded && !subLoading && state.data && !state.data.needs_generation) {
      setSubLoading(true);
      fetchThemeNetwork(projectId, filters, true)
        .then((d) => { setState({ loading: false, data: d }); setSubLoaded(true); })
        .catch(() => { /* mantiene il grafo senza subnodes */ })
        .finally(() => setSubLoading(false));
    }
  }
```
  2. Nella riga del toggle, sostituisci:
```tsx
              <label className="flex shrink-0 cursor-pointer items-center gap-1 text-xs text-muted-foreground">
                <input type="checkbox" checked={showSub} onChange={(e) => setShowSub(e.target.checked)} />
                Mostra sottotemi
              </label>
```
con:
```tsx
              <label className="flex shrink-0 cursor-pointer items-center gap-1 text-xs text-muted-foreground">
                <input type="checkbox" checked={showSub} onChange={(e) => onToggleSub(e.target.checked)} />
                Mostra sottotemi{subLoading ? " …" : ""}
              </label>
```
(Il `load()` iniziale resta `fetchThemeNetwork(projectId, filters)` — senza subnodes → apertura veloce. Zoom/pan/tooltip/`layout` useMemo invariati.)

- [ ] **Step 6: vitest intero + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test verdi + build OK (tsc: `fetchThemeNetwork` 3° arg, nuovi stati tipati).

- [ ] **Step 7: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/themes/ThemeNetwork.tsx frontend/src/api.test.ts
git commit -m "$(printf 'feat(themes): subnodes lazy nel grafo (refetch al toggle)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** cache LRU → Task 1; subnodes lazy (`include_subnodes` + param `subnodes`) → Task 2 Step 3/5 + Task 3; fetch snello (`columns`+`_NETWORK_COLUMNS`) → Task 2 Step 4; cache nell'endpoint (chiave tax_ver/data_ver) → Task 2 Step 5; refetch frontend → Task 3 Step 5. Ramo `needs_generation` trascritto verbatim (nessun subnodes key, come oggi). Fuori scope (assign_themes/precompute/Redis) non in alcun task ✓.

**Placeholder scan:** ogni step ha codice completo e comandi con output atteso. Nessun TBD.

**Type consistency:** `theme_network(..., include_subnodes=True)` definito in Task 2 e usato dall'endpoint (`include_subnodes=subnodes`); `_fetch_rows(..., columns=_MENTION_COLUMNS)` default invariato, theme-network passa `_NETWORK_COLUMNS`; `graph_cache.get/put/clear/_MAXSIZE` (Task 1) usati in Task 2 endpoint e test; `fetchThemeNetwork(projectId, filters, subnodes)` (Task 3) coerente con l'uso in ThemeNetwork.tsx.

**Rischi:** (a) parity: `theme_network` default `include_subnodes=True` → `test_theme_network.py` esistente invariato; endpoint default `subnodes=False` cambia SOLO la risposta di default (subnodes vuoti finché non richiesti) — comportamento voluto. (b) cache-hit test: monkeypatch di `analytics.theme_network` (nome nel namespace del modulo endpoint) + `graph_cache.clear()` → deterministico; chiavi con project/tax_ver/data_ver unici per test. (c) `ProviderKey`... n/a. (d) `data_ver`/`tax_ver`: query `max`/`count` banali, nessun GROUP BY → Postgres-safe. (e) fetch snello: `published_at` non in `_NETWORK_COLUMNS` → guard `"published_at" in row` salta il processing (il grafo non lo usa); default `_MENTION_COLUMNS` preserva il fix datetime per gli altri chiamanti. (f) frontend: refetch solo al 1° ON (guard `!subLoaded && !subLoading`); errore refetch → grafo resta senza subnodes (nessun crash); `layout` keyed `[state.data, showSub]` si ricalcola quando `state.data` è rimpiazzato.

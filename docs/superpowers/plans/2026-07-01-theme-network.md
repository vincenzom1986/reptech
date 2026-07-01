# Network grafo dei temi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un grafo a forze dei temi (nodi=temi, archi=co-occorrenza) per vedere quali temi sono discussi insieme, quali isolati, e quanto le discussioni sono cross-tema.

**Architecture:** Backend: funzione PURA `theme_network(rows, taxonomy, name_by_id, min_weight)` in `themes.py` (co-occorrenza via `assign_themes`) + endpoint lazy `GET /analytics/theme-network`. Frontend: dep `d3-force` per il layout, componente `ThemeNetwork` in SVG React, lazy nella sezione Temi.

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, d3-force (NUOVA dep), SVG.

## Global Constraints
- `theme_network` vive in `themes.py` (NON insights.py): `themes.py` importa già da `insights.py` (`week_start`) → metterlo in insights creerebbe un ciclo. `themes.py` ha già `assign_themes`, `_bucket_sentiment`, `_num`.
- Funzione PURA e deterministica (nessun I/O) → testata direttamente. Nessuna parità pure/SQL (opera su rows già fetchate, non è un GROUP BY SQL).
- **Smoke Postgres OBBLIGATORIO** (Task 1): l'endpoint usa `_fetch_rows` → throwaway `ri-citest-db` :5544, MAI il DB reale; `perl -e 'alarm 240; exec @ARGV' <cmd>`.
- Nessuna chiamata LLM (taxonomy già esistente).
- Frontend: NIENTE component-test (no jsdom) → la logica pura testabile è `theme_network` (backend) + `sentimentColor` (frontend). Verifica frontend = `npx vitest run` + `npm run build`.
- Nuova dep `d3-force` (+`@types/d3-force`) committata in `package.json` + `package-lock.json` (gira in CI `npm ci`/build).
- Rispettare i filtri globali (date/canale/exclude_spam/exclude_duplicates). `.venv/bin/python` (bare `python` non in PATH).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/themes.py` — `theme_network`.
- `backend/app/api/analytics.py` — endpoint `theme-network`.
- `backend/tests/test_theme_network.py` (NUOVO).
- `frontend/package.json` + `package-lock.json` — dep `d3-force`.
- `frontend/src/api.ts` — tipi + `fetchThemeNetwork`.
- `frontend/src/lib/sentimentColor.ts` (NUOVO) + `.test.ts`.
- `frontend/src/components/themes/ThemeNetwork.tsx` (NUOVO).
- `frontend/src/components/themes/ThemesPanel.tsx` — integrazione.

---

### Task 1: Backend — `theme_network` pura + endpoint lazy

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_theme_network.py` (nuovo)

**Interfaces:**
- Produces: `theme_network(rows, taxonomy, name_by_id, min_weight=1) -> {"nodes":[{id,name,volume,reach,sentiment_score}], "edges":[{source,target,weight}], "stats":{classified,multi_theme,cross_theme_pct,isolated}}`; endpoint `GET /projects/{id}/analytics/theme-network`.

- [ ] **Step 1: Test della funzione pura + endpoint** — crea `backend/tests/test_theme_network.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.main import app
from app.models import Project, Mention, ProjectThemes
from app.metrics.themes import theme_network

_TAX = [
    {"id": "prezzi", "name": "Prezzi", "keywords": ["prezzo", "caro"]},
    {"id": "gusto", "name": "Gusto", "keywords": ["buono", "gustoso"]},
    {"id": "salute", "name": "Salute", "keywords": ["salute", "omega"]},
]


def test_theme_network_cooccurrence_and_stats():
    rows = [
        {"text": "prezzo troppo caro ma buono", "sentiment": 0.5, "reach": 10},   # prezzi+gusto
        {"text": "che prezzo assurdo", "sentiment": -0.8, "reach": 5},            # prezzi
        {"text": "buono e fa bene alla salute omega", "sentiment": 0.9, "reach": 20},  # gusto+salute
        {"text": "niente tema qui", "sentiment": 0.0, "reach": 1},                # nessuno
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    nodes = {n["id"]: n for n in net["nodes"]}
    assert set(nodes) == {"prezzi", "gusto", "salute"}
    assert nodes["prezzi"]["volume"] == 2 and nodes["prezzi"]["name"] == "Prezzi"
    assert nodes["gusto"]["volume"] == 2 and nodes["gusto"]["reach"] == 30  # 10 + 20
    # archi: prezzi-gusto (1), gusto-salute (1)
    edge = {(e["source"], e["target"]): e["weight"] for e in net["edges"]}
    assert edge.get(("gusto", "prezzi")) == 1 and edge.get(("gusto", "salute")) == 1
    st = net["stats"]
    assert st["classified"] == 3        # 3 mention matchano ≥1 tema (la 4a no)
    assert st["multi_theme"] == 2       # 2 mention matchano ≥2 temi
    assert st["cross_theme_pct"] == round(2 / 3 * 100, 1)
    assert st["isolated"] == []         # tutti connessi


def test_theme_network_isolated_and_min_weight():
    rows = [
        {"text": "prezzo caro", "sentiment": None, "reach": 0},   # prezzi (solo)
        {"text": "prezzo caro", "sentiment": None, "reach": 0},   # prezzi (solo)
        {"text": "buono salute omega", "sentiment": 0.2, "reach": 0},  # gusto+salute
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    assert net["nodes"]  # prezzi, gusto, salute presenti
    assert "prezzi" in net["stats"]["isolated"]  # prezzi non co-occorre con altri
    assert {(e["source"], e["target"]) for e in net["edges"]} == {("gusto", "salute")}
    assert next(n for n in net["nodes"] if n["id"] == "prezzi")["sentiment_score"] is None
    # min_weight=2 elimina l'arco di peso 1
    net2 = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX}, min_weight=2)
    assert net2["edges"] == []


def _seed(db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="TN", org_id=db_org_id); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=_TAX, model="fake", sample_size=0))
        for i, txt in enumerate(["prezzo caro ma buono", "che prezzo", "buono salute omega"]):
            s.add(Mention(project_id=p.id, text=txt, channel="x", sentiment=0.0,
                          published_at=datetime(2026, 5, 1, 12, i, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_theme_network_endpoint(client, db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    r = client.get(f"/projects/{pid}/analytics/theme-network")
    assert r.status_code == 200
    body = r.json()
    assert body["needs_generation"] is False
    assert {n["id"] for n in body["nodes"]} <= {"prezzi", "gusto", "salute"}
    assert "stats" in body and "cross_theme_pct" in body["stats"]


def test_theme_network_endpoint_no_taxonomy(client, db_engine, db_org_id):
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="NoTax", org_id=db_org_id); s.add(p); s.flush()
        pid = p.id; s.commit()
    r = client.get(f"/projects/{pid}/analytics/theme-network")
    assert r.status_code == 200 and r.json()["needs_generation"] is True
    assert r.json()["nodes"] == []
```
> NB: verifica in `test_analytics_summary_api.py`/`test_summary_enrichment.py` come creano `ProjectThemes` (nome campi: `themes`, `model`, `sample_size`) e `Mention` (campi obbligatori) e allinea `_seed`/`_TAX` se un campo differisce. Verifica anche che `assign_themes` matchi via keyword sui `text` del seed (le keyword devono comparire nei testi).

- [ ] **Step 2: esegui → falliscono (funzione/endpoint assenti)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py -q`
Expected: FAIL (ImportError `theme_network` / 404 endpoint).

- [ ] **Step 3: implementa `theme_network` in `themes.py`** — in `backend/app/metrics/themes.py` assicurati degli import in testa: `from collections import Counter, defaultdict` (già presenti se usati; aggiungi se mancano) e `from itertools import combinations`. Aggiungi la funzione:
```python
def theme_network(rows: list[dict], taxonomy: list[dict], name_by_id: dict, min_weight: int = 1) -> dict:
    by_theme, classified = assign_themes(rows, taxonomy)
    # set di temi per mention via identità dell'oggetto riga (una riga sta in più by_theme)
    row_themes: dict[int, set] = defaultdict(set)
    for tid, rws in by_theme.items():
        for r in rws:
            row_themes[id(r)].add(tid)
    nodes = []
    for t in taxonomy:
        tid = t["id"]
        trows = by_theme.get(tid, [])
        if not trows:
            continue
        sents = [float(r["sentiment"]) for r in trows if r.get("sentiment") is not None]
        nodes.append({
            "id": tid,
            "name": name_by_id.get(tid, tid),
            "volume": len(trows),
            "reach": round(sum(_num(r.get("reach")) for r in trows)),
            "sentiment_score": round(sum(sents) / len(sents), 3) if sents else None,
        })
    node_ids = {n["id"] for n in nodes}
    weights: Counter = Counter()
    multi = 0
    for tset in row_themes.values():
        if len(tset) >= 2:
            multi += 1
            for a, b in combinations(sorted(tset), 2):
                weights[(a, b)] += 1
    edges = [{"source": a, "target": b, "weight": w}
             for (a, b), w in weights.items() if w >= min_weight]
    edges.sort(key=lambda e: (-e["weight"], e["source"], e["target"]))
    connected = {e["source"] for e in edges} | {e["target"] for e in edges}
    isolated = sorted(nid for nid in node_ids if nid not in connected)
    stats = {
        "classified": classified,
        "multi_theme": multi,
        "cross_theme_pct": round(multi / classified * 100, 1) if classified else 0.0,
        "isolated": isolated,
    }
    return {"nodes": nodes, "edges": edges, "stats": stats}
```

- [ ] **Step 4: aggiungi l'endpoint in `analytics.py`** — aggiungi `_load_taxonomy` all'import esistente da sql_summary e importa `theme_network`:
```python
from app.metrics.sql_summary import sql_summary, peak_context, _load_taxonomy
from app.metrics.themes import theme_network
```
E l'endpoint (dopo `analytics_wordcloud`):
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
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    taxonomy, name_by_id = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {"nodes": [], "edges": [],
                "stats": {"classified": 0, "multi_theme": 0, "cross_theme_pct": 0.0, "isolated": []},
                "needs_generation": True}
    rows = _fetch_rows(db, project_id, frm, to, channel,
                       exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    return {**theme_network(rows, taxonomy, name_by_id, min_weight), "needs_generation": False}
```

- [ ] **Step 5: esegui i test (SQLite) → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py -q`
Expected: PASS (4 test).

- [ ] **Step 6: suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS.

- [ ] **Step 7: Smoke Postgres (throwaway :5544, MAI il DB reale)**
```bash
docker rm -f ri-citest-db 2>/dev/null
docker run -d --name ri-citest-db -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=ri_citest -p 5544:5432 postgres:16
for i in $(seq 1 30); do docker exec ri-citest-db pg_isready -U postgres -d ri_citest >/dev/null 2>&1 && break; sleep 1; done
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend
TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5544/ri_citest perl -e 'alarm 240; exec @ARGV' .venv/bin/python -m pytest tests/test_theme_network.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (l'endpoint usa `_fetch_rows`, già Postgres-safe).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/themes.py backend/app/api/analytics.py backend/tests/test_theme_network.py
git commit -m "$(printf 'feat(themes): theme_network (co-occorrenza temi) + endpoint lazy /analytics/theme-network\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — dep d3-force + ThemeNetwork (SVG) + integrazione

**Files:**
- Modify: `frontend/package.json` + `frontend/package-lock.json` (dep)
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/lib/sentimentColor.ts` + `frontend/src/lib/sentimentColor.test.ts`
- Create: `frontend/src/components/themes/ThemeNetwork.tsx`
- Modify: `frontend/src/components/themes/ThemesPanel.tsx`

**Interfaces:**
- Consumes: endpoint `theme-network` (Task 1); `InfoHint` (`@/components/dashboard/InfoHint`); `qs`/`apiFetch` (api.ts).
- Produces: `fetchThemeNetwork(projectId, filters) -> Promise<ThemeNetwork>`; `sentimentColor(score:number|null):string`.

- [ ] **Step 1: installa la dep** (aggiorna package.json + lock)
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend
npm install d3-force@^3 && npm install -D @types/d3-force@^3
```
Verifica che `d3-force` sia in `dependencies` e `@types/d3-force` in `devDependencies`; `package-lock.json` aggiornato.

- [ ] **Step 2: `sentimentColor` pura + test** — crea `frontend/src/lib/sentimentColor.ts`:
```ts
export function sentimentColor(score: number | null): string {
  if (score == null) return "hsl(var(--muted-foreground))";
  if (score > 0.15) return "hsl(var(--pos))";
  if (score < -0.15) return "hsl(var(--neg))";
  return "hsl(var(--neu))";
}
```
e `frontend/src/lib/sentimentColor.test.ts`:
```ts
import { expect, test } from "vitest";
import { sentimentColor } from "./sentimentColor";

test("sentimentColor maps score to sentiment CSS vars", () => {
  expect(sentimentColor(null)).toContain("muted-foreground");
  expect(sentimentColor(0.5)).toContain("--pos");
  expect(sentimentColor(-0.5)).toContain("--neg");
  expect(sentimentColor(0)).toContain("--neu");
  expect(sentimentColor(0.15)).toContain("--neu");  // boundary: non > 0.15
});
```

- [ ] **Step 3: api.ts — tipi + fetch** — aggiungi:
```ts
export interface ThemeNetworkNode { id: string; name: string; volume: number; reach: number; sentiment_score: number | null }
export interface ThemeNetworkEdge { source: string; target: string; weight: number }
export interface ThemeNetworkStats { classified: number; multi_theme: number; cross_theme_pct: number; isolated: string[] }
export interface ThemeNetwork { nodes: ThemeNetworkNode[]; edges: ThemeNetworkEdge[]; stats: ThemeNetworkStats; needs_generation: boolean }

export async function fetchThemeNetwork(projectId: number, filters: AnalyticsFilters = {}): Promise<ThemeNetwork> {
  const r = await apiFetch(`/projects/${projectId}/analytics/theme-network${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchThemeNetwork failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: `ThemeNetwork.tsx`** — crea `frontend/src/components/themes/ThemeNetwork.tsx`:
```tsx
import { useMemo, useState } from "react";
import { forceSimulation, forceManyBody, forceLink, forceCenter, forceCollide } from "d3-force";
import { AnalyticsFilters, ThemeNetwork as TN, fetchThemeNetwork } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { sentimentColor } from "@/lib/sentimentColor";

const W = 640, H = 440;
const radius = (v: number, vmax: number) => 5 + Math.sqrt(v) / Math.sqrt(Math.max(1, vmax)) * 26;

export function ThemeNetwork({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [state, setState] = useState<{ loading: boolean; data?: TN; error?: boolean }>({ loading: false });
  const [hover, setHover] = useState<string | null>(null);

  function load() {
    if (state.loading || state.data || state.error) return;
    setState({ loading: true });
    fetchThemeNetwork(projectId, filters)
      .then((d) => setState({ loading: false, data: d }))
      .catch(() => setState({ loading: false, error: true }));
  }

  const layout = useMemo(() => {
    const d = state.data;
    if (!d || d.nodes.length === 0) return null;
    const vmax = Math.max(...d.nodes.map((n) => n.volume));
    const wmax = Math.max(1, ...d.edges.map((e) => e.weight));
    const nodes = d.nodes.map((n) => ({ ...n, x: W / 2, y: H / 2 })) as any[];
    const links = d.edges.map((e) => ({ ...e })) as any[];
    const sim = forceSimulation(nodes)
      .force("charge", forceManyBody().strength(-140))
      .force("link", forceLink(links).id((n: any) => n.id).distance(90).strength(0.35))
      .force("center", forceCenter(W / 2, H / 2))
      .force("collide", forceCollide().radius((n: any) => radius(n.volume, vmax) + 4))
      .stop();
    for (let i = 0; i < 300; i++) sim.tick();
    const degree: Record<string, number> = {};
    links.forEach((l) => { degree[l.source.id] = (degree[l.source.id] || 0) + 1; degree[l.target.id] = (degree[l.target.id] || 0) + 1; });
    return { nodes, links, vmax, wmax, degree };
  }, [state.data]);

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          Rete dei temi
          <InfoHint text="Ogni nodo è un tema (dimensione = volume, colore = sentiment). Un arco collega due temi discussi insieme (spessore = quante discussioni li toccano entrambi). Temi vicini/collegati sono correlati; quelli isolati sono discussi a sé." />
        </CardTitle>
      </CardHeader>
      <CardContent>
        {!state.data && !state.error && (
          <button type="button" onClick={load} disabled={state.loading}
            className="text-xs font-medium text-primary hover:underline disabled:opacity-60">
            {state.loading ? "Sto calcolando…" : "Mostra rete dei temi"}
          </button>
        )}
        {state.error && <p className="text-sm text-neg">Rete non disponibile</p>}
        {state.data?.needs_generation && <p className="text-sm text-muted-foreground">Genera prima i temi per vedere la rete.</p>}
        {state.data && !state.data.needs_generation && layout && (
          <>
            <p className="mb-2 text-xs text-muted-foreground">
              {state.data.stats.cross_theme_pct}% delle discussioni tocca più temi · {state.data.stats.isolated.length} temi isolati
            </p>
            <div className="relative">
              <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ maxHeight: 460 }}>
                {layout.links.map((l: any, i: number) => (
                  <line key={i} x1={l.source.x} y1={l.source.y} x2={l.target.x} y2={l.target.y}
                    stroke="hsl(var(--muted-foreground))" strokeOpacity={0.25}
                    strokeWidth={1 + (l.weight / layout.wmax) * 5} />
                ))}
                {layout.nodes.map((n: any) => {
                  const r = radius(n.volume, layout.vmax);
                  const iso = state.data!.stats.isolated.includes(n.id);
                  return (
                    <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                      <circle cx={n.x} cy={n.y} r={r} fill={sentimentColor(n.sentiment_score)} fillOpacity={0.8}
                        stroke={iso ? "hsl(var(--muted-foreground))" : "white"} strokeWidth={iso ? 1} strokeDasharray={iso ? "3 2" : undefined} />
                      {(r > 14 || hover === n.id) && (
                        <text x={n.x} y={n.y - r - 3} textAnchor="middle" fontSize={10} fill="hsl(var(--foreground))">{n.name}</text>
                      )}
                    </g>
                  );
                })}
              </svg>
              {hover && (() => {
                const n = layout.nodes.find((x: any) => x.id === hover)!;
                return (
                  <div className="pointer-events-none absolute left-2 top-2 rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                    <div className="font-medium">{n.name}</div>
                    <div className="text-muted-foreground">Volume: {n.volume.toLocaleString("it-IT")} · Reach: {n.reach.toLocaleString("it-IT")}</div>
                    <div className="text-muted-foreground">Temi connessi: {layout.degree[n.id] || 0}</div>
                  </div>
                );
              })()}
            </div>
          </>
        )}
        {state.data && !state.data.needs_generation && !layout && (
          <p className="text-sm text-muted-foreground">Nessun tema nel periodo.</p>
        )}
      </CardContent>
    </Card>
  );
}
```
> NB: il JSX `strokeWidth={iso ? 1}` va scritto valido — usa `strokeWidth={iso ? 1 : 1.5}`. Assicurati che il componente compili con tsc (tipi `any` sui nodi d3 sono accettabili qui perché d3-force muta gli oggetti aggiungendo x/y).

- [ ] **Step 5: integra in `ThemesPanel.tsx`** — importa `import { ThemeNetwork } from "./ThemeNetwork";` e rendi `<ThemeNetwork projectId={projectId} filters={filters} />` sotto `<ThemeBubble … />` (dentro il blocco che mostra i temi quando `data` è presente).

- [ ] **Step 6: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test verdi (esistenti + `sentimentColor`) + build OK (tsc: `d3-force` risolto, tipi ThemeNetwork, nessun errore JSX).

- [ ] **Step 7: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/package.json frontend/package-lock.json frontend/src/api.ts frontend/src/lib/sentimentColor.ts frontend/src/lib/sentimentColor.test.ts frontend/src/components/themes/ThemeNetwork.tsx frontend/src/components/themes/ThemesPanel.tsx
git commit -m "$(printf 'feat(themes): grafo rete dei temi (d3-force + SVG), lazy nella sezione Temi\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** `theme_network` pura (co-occorrenza/stats/isolati/min_weight) → Task 1; endpoint lazy + filtri + needs_generation → Task 1; smoke Postgres → Task 1 Step 7; dep d3-force → Task 2.1; `sentimentColor` pura+test → Task 2.2; tipi+fetch → Task 2.3; `ThemeNetwork` (layout d3-force + SVG + hover + stats + isolati + lazy) → Task 2.4; integrazione ThemesPanel + InfoHint → Task 2.5. Fuori scope (audience/lead-lag/cluster-color/LLM) NON in alcun task ✓.

**Placeholder scan:** codice completo per backend e frontend. Il NB di Task 1 Step 1 (allineare `_seed`/campi ProjectThemes/Mention al pattern esistente) e il NB di Task 2 Step 4 (`strokeWidth` ternario valido) sono chiarimenti, non placeholder di logica.

**Type consistency:** `theme_network(rows,taxonomy,name_by_id,min_weight=1)` (backend) ↔ endpoint; `ThemeNetwork{nodes,edges,stats,needs_generation}` (api.ts) ↔ JSON endpoint; `fetchThemeNetwork(projectId,filters)` ↔ `ThemeNetwork.tsx`; `sentimentColor(score)` ↔ uso nei `<circle>`; `InfoHint({text})`.

**Rischi:** (a) ciclo import → `theme_network` in themes.py (non insights). (b) `_load_taxonomy` importato da sql_summary (già usato lì; underscore ma riuso legittimo). (c) d3-force muta i nodi (aggiunge x/y) → tipizzati `any` nel layout, accettabile. (d) simulazione a 300 tick sincroni → layout stabile, nessun loop d'animazione. (e) `strokeWidth` ternario deve avere due rami. (f) nuova dep in dependencies + lock committato → CI `npm ci` la installa.

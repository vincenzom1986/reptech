# Sottotemi (keyword) nel grafo temi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Grafo "Rete dei temi" a 2 livelli: dietro un toggle, ogni tema espande i suoi sotto-nodi keyword. Deterministico, nessun costo LLM.

**Architecture:** Backend: `theme_network` (pura) guadagna `subnodes`/`subedges` (keyword del tema + link padre-figlio), calcolati dal subset già assegnato. Frontend: `ThemeNetwork` con toggle "Mostra sottotemi" + rendering d3-force a 2 livelli.

**Tech Stack:** FastAPI (pure Python + `re`), React+TS, d3-force (già presente).

## Global Constraints
- `theme_network` resta PURA/deterministica (in `themes.py`); campi `subnodes`/`subedges` additivi. Calcolo sul subset `trows` (righe del tema), no ri-fetch/LLM. `re` già importato.
- Nessun cambio SQL → smoke Postgres NON necessario. Nessuna nuova dipendenza.
- Frontend: NIENTE component-test (no jsdom) → verifica `npx vitest run` (esistenti verdi) + `npm run build`.
- Endpoint invariato (campi additivi) → test/endpoint esistenti restano verdi.
- Rispettare i filtri globali (i sottotemi si calcolano sulle stesse righe). Riusare `sentimentColor` (colore sotto-nodo = tema padre).
- Backend: `cd backend && .venv/bin/python -m pytest`. Frontend: `cd frontend && npx vitest run && npm run build`. `.venv/bin/python`.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/themes.py` — `theme_network` + `subnodes`/`subedges`.
- `backend/tests/test_theme_network.py` — test dei sotto-nodi.
- `frontend/src/api.ts` — tipi `ThemeNetworkSubNode`/`SubEdge` + `ThemeNetwork`.
- `frontend/src/components/themes/ThemeNetwork.tsx` — toggle + rendering 2 livelli.

---

### Task 1: Backend — `subnodes`/`subedges` in `theme_network`

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Test: `backend/tests/test_theme_network.py`

**Interfaces:**
- Produces: `theme_network(...)` ritorna anche `"subnodes": [{"id","theme_id","label","volume"}]` (id = `"<theme_id>::<kw>"`, solo volume>0, sort `(theme_id,-volume,label)`) e `"subedges": [{"source": theme_id, "target": subnode_id}]`.

- [ ] **Step 1: Aggiungi il test** — in `backend/tests/test_theme_network.py` aggiungi (riusa `_TAX`; le sue keyword sono note — es. prezzi=["prezzo","caro"], gusto=["buono","gustoso"], salute=["salute","omega"]; verifica le keyword reali di `_TAX` nel file e adegua le asserzioni):
```python
def test_theme_network_subnodes_and_subedges():
    rows = [
        {"text": "prezzo troppo caro", "sentiment": 0.0, "reach": 0},   # prezzi: 'prezzo' + 'caro'
        {"text": "che prezzo assurdo", "sentiment": 0.0, "reach": 0},   # prezzi: solo 'prezzo'
        {"text": "buono e gustoso", "sentiment": 0.0, "reach": 0},      # gusto: 'buono' + 'gustoso'
    ]
    net = theme_network(rows, _TAX, {t["id"]: t["name"] for t in _TAX})
    subs = {s["id"]: s["volume"] for s in net["subnodes"]}
    assert subs.get("prezzi::prezzo") == 2   # 2 mention citano 'prezzo'
    assert subs.get("prezzi::caro") == 1      # 1 cita 'caro'
    assert subs.get("gusto::buono") == 1 and subs.get("gusto::gustoso") == 1
    # keyword di 'salute' non citate → nessun sotto-nodo salute
    assert not any(s["theme_id"] == "salute" for s in net["subnodes"])
    # subedges padre-figlio coerenti coi subnodes
    assert {"source": "prezzi", "target": "prezzi::prezzo"} in net["subedges"]
    ids = {s["id"] for s in net["subnodes"]}
    assert all(e["target"] in ids and e["source"] == e["target"].split("::")[0] for e in net["subedges"])
```
> NB: apri il file e conferma le keyword esatte di `_TAX` (definito in cima a `test_theme_network.py`); se differiscono, adegua i testi del seed così che le keyword compaiano.

- [ ] **Step 2: esegui → fallisce (`subnodes` assente)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py::test_theme_network_subnodes_and_subedges -q`
Expected: FAIL (KeyError `subnodes`).

- [ ] **Step 3: implementa in `theme_network` (`themes.py`)** — dentro `def theme_network(...)`, PRIMA del `return`, dopo aver costruito `nodes`/`edges`/`stats`, aggiungi il calcolo dei sotto-nodi iterando la taxonomy e riusando `by_theme`:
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
```
e cambia il return in:
```python
    return {"nodes": nodes, "edges": edges, "stats": stats, "subnodes": subnodes, "subedges": subedges}
```

- [ ] **Step 4: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_theme_network.py -q`
Expected: PASS (esistenti + nuovo).

- [ ] **Step 5: suite intera (SQLite) verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS (campi additivi, endpoint invariato).

- [ ] **Step 6: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/themes.py backend/tests/test_theme_network.py
git commit -m "$(printf 'feat(themes): subnodes/subedges keyword in theme_network (sottotemi)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — toggle "Mostra sottotemi" + rendering 2 livelli

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/themes/ThemeNetwork.tsx`

**Interfaces:**
- Consumes: `subnodes`/`subedges` (Task 1); `sentimentColor` (colore = tema padre).

- [ ] **Step 1: `api.ts` — tipi** — aggiungi i due tipi e i due campi a `ThemeNetwork`:
```ts
export interface ThemeNetworkSubNode { id: string; theme_id: string; label: string; volume: number }
export interface ThemeNetworkSubEdge { source: string; target: string }
```
e nell'interfaccia `ThemeNetwork` aggiungi `subnodes: ThemeNetworkSubNode[]; subedges: ThemeNetworkSubEdge[]` (accanto a `nodes/edges/stats/needs_generation`).

- [ ] **Step 2: `ThemeNetwork.tsx` — sostituisci l'intero file** con:
```tsx
import { useMemo, useState } from "react";
import { forceSimulation, forceManyBody, forceLink, forceCenter, forceCollide } from "d3-force";
import { AnalyticsFilters, ThemeNetwork as TN, fetchThemeNetwork } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { sentimentColor } from "@/lib/sentimentColor";
import { postTypeLabel } from "@/lib/postTypeLabel";

const W = 640, H = 440;
const radius = (v: number, vmax: number) => 5 + Math.sqrt(v) / Math.sqrt(Math.max(1, vmax)) * 26;

export function ThemeNetwork({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [state, setState] = useState<{ loading: boolean; data?: TN; error?: boolean }>({ loading: false });
  const [hover, setHover] = useState<string | null>(null);
  const [showSub, setShowSub] = useState(false);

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
    const themeColor: Record<string, string> = {};
    const themeName: Record<string, string> = {};
    d.nodes.forEach((t) => { themeColor[t.id] = sentimentColor(t.sentiment_score); themeName[t.id] = t.name; });
    // "Temi connessi" conta solo gli archi tema-tema (stabile a prescindere dal toggle)
    const degree: Record<string, number> = {};
    d.edges.forEach((e) => { degree[e.source] = (degree[e.source] || 0) + 1; degree[e.target] = (degree[e.target] || 0) + 1; });
    const nodes: any[] = d.nodes.map((n) => ({ ...n, kind: "theme", x: W / 2, y: H / 2 }));
    const links: any[] = d.edges.map((e) => ({ ...e }));
    if (showSub) {
      d.subnodes.forEach((s) => nodes.push({ ...s, kind: "sub", x: W / 2, y: H / 2 }));
      d.subedges.forEach((e) => links.push({ ...e, sub: true }));
    }
    const sim = forceSimulation(nodes)
      .force("charge", forceManyBody().strength(-120))
      .force("link", forceLink(links).id((n: any) => n.id)
        .distance((l: any) => (l.sub ? 32 : 90)).strength((l: any) => (l.sub ? 0.6 : 0.35)))
      .force("center", forceCenter(W / 2, H / 2))
      .force("collide", forceCollide().radius((n: any) => (n.kind === "sub" ? 6 : radius(n.volume, vmax) + 4)))
      .stop();
    for (let i = 0; i < 300; i++) sim.tick();
    return { nodes, links, vmax, wmax, degree, themeColor, themeName };
  }, [state.data, showSub]);

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          Rete dei temi
          <InfoHint text="Ogni nodo è un tema (dimensione = volume, colore = sentiment). Un arco collega due temi discussi insieme (spessore = quante discussioni li toccano entrambi). Attiva 'Mostra sottotemi' per vedere le keyword che compongono ciascun tema." />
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
            <div className="mb-2 flex items-center justify-between gap-2">
              <p className="text-xs text-muted-foreground">
                {state.data.stats.cross_theme_pct}% delle discussioni tocca più temi · {state.data.stats.isolated.length} temi isolati
              </p>
              <label className="flex shrink-0 cursor-pointer items-center gap-1 text-xs text-muted-foreground">
                <input type="checkbox" checked={showSub} onChange={(e) => setShowSub(e.target.checked)} />
                Mostra sottotemi
              </label>
            </div>
            <div className="relative">
              <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ maxHeight: 460 }}>
                {layout.links.map((l: any, i: number) => (
                  <line key={i} x1={l.source.x} y1={l.source.y} x2={l.target.x} y2={l.target.y}
                    stroke="hsl(var(--muted-foreground))" strokeOpacity={l.sub ? 0.15 : 0.25}
                    strokeWidth={l.sub ? 1 : 1 + (l.weight / layout.wmax) * 5} />
                ))}
                {layout.nodes.map((n: any) => {
                  if (n.kind === "sub") {
                    return (
                      <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                        <circle cx={n.x} cy={n.y} r={4} fill={layout.themeColor[n.theme_id] || "hsl(var(--muted-foreground))"} fillOpacity={0.5} stroke="white" strokeWidth={0.75} />
                        {hover === n.id && <text x={n.x} y={n.y - 7} textAnchor="middle" fontSize={9} fill="hsl(var(--foreground))">{n.label}</text>}
                      </g>
                    );
                  }
                  const r = radius(n.volume, layout.vmax);
                  const iso = state.data!.stats.isolated.includes(n.id);
                  return (
                    <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                      <circle cx={n.x} cy={n.y} r={r} fill={sentimentColor(n.sentiment_score)} fillOpacity={0.8}
                        stroke={iso ? "hsl(var(--muted-foreground))" : "white"} strokeWidth={iso ? 1 : 1.5} strokeDasharray={iso ? "3 2" : undefined} />
                      {(r > 14 || hover === n.id) && (
                        <text x={n.x} y={n.y - r - 3} textAnchor="middle" fontSize={10} fill="hsl(var(--foreground))">{n.name}</text>
                      )}
                    </g>
                  );
                })}
              </svg>
              {hover && (() => {
                const n = layout.nodes.find((x: any) => x.id === hover);
                if (!n) return null;
                if (n.kind === "sub") {
                  return (
                    <div className="pointer-events-none absolute left-2 top-2 rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                      <div className="font-medium">{n.label}</div>
                      <div className="text-muted-foreground">Sottotema di {layout.themeName[n.theme_id]}</div>
                      <div className="text-muted-foreground">Volume: {n.volume.toLocaleString("it-IT")}</div>
                    </div>
                  );
                }
                return (
                  <div className="pointer-events-none absolute left-2 top-2 rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                    <div className="font-medium">{n.name}</div>
                    <div className="text-muted-foreground">Volume: {n.volume.toLocaleString("it-IT")} · Reach: {n.reach.toLocaleString("it-IT")}</div>
                    <div className="text-muted-foreground">Temi connessi: {layout.degree[n.id] || 0}</div>
                    {n.media?.length > 0 && (
                      <div className="text-muted-foreground">Formati: {n.media.slice(0, 3).map((m: any) => `${m.label} ${Math.round((m.count / n.volume) * 100)}%`).join(" · ")}</div>
                    )}
                    {n.post_types?.length > 0 && (
                      <div className="text-muted-foreground">Tipi: {n.post_types.slice(0, 3).map((p: any) => `${postTypeLabel(p.type)} ${Math.round((p.count / n.volume) * 100)}%`).join(" · ")}</div>
                    )}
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

- [ ] **Step 3: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: tipi `ThemeNetworkSubNode`/`SubEdge` coerenti, nessun errore JSX).

- [ ] **Step 4: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/themes/ThemeNetwork.tsx
git commit -m "$(printf 'feat(themes): toggle sottotemi (keyword) nel grafo rete-temi\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** `subnodes`/`subedges` keyword-satellite + parent-child (+test) → Task 1; tipi + toggle "Mostra sottotemi" + rendering 2 livelli (sotto-nodi piccoli colorati per tema padre, link tenue, tooltip keyword) → Task 2. Fuori scope (keyword-keyword co-occ / top-termini / LLM) NON in alcun task ✓.

**Placeholder scan:** codice completo per backend (calcolo+return+test) e frontend (tipi + intero componente). L'unico NB (verificare le keyword reali di `_TAX` nel test) è un controllo di conformità, non un placeholder di logica.

**Type consistency:** `theme_network` → `{…, subnodes:[{id,theme_id,label,volume}], subedges:[{source,target}]}` ↔ `ThemeNetworkSubNode/SubEdge` (api.ts) ↔ uso in `ThemeNetwork` (`d.subnodes`/`d.subedges`, `n.kind`, `layout.themeColor[n.theme_id]`, `layout.themeName`); `degree` da `d.edges` (solo tema-tema) → "Temi connessi" non gonfiato dai sottotemi.

**Rischi:** (a) sub-node color: `layout.themeColor[n.theme_id]` (mappa da d.nodes) → colore del tema padre; fallback muted. (b) degree calcolato da `d.edges` (non dai link misti) → corretto anche con toggle ON. (c) toggle ricalcola il layout (`useMemo` keyed `[state.data, showSub]`) → posizioni stabili. (d) subedges usano `source=theme_id`/`target=sid`: entrambi presenti nei sim-nodes quando showSub (i temi ci sono sempre, i subnodes aggiunti) → forceLink risolve. (e) perf backend: match per-keyword sul subset `trows` (poche keyword) → costo contenuto, endpoint resta lazy.

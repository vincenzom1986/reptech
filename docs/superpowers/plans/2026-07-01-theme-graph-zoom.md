# Zoom/pan del grafo Rete dei temi — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Zoom (rotella + bottoni) e pan (trascinamento) sul grafo "Rete dei temi", per navigare temi e sottotemi.

**Architecture:** Frontend-only, nessuna dipendenza. Helper puro `zoomAt` (matematica zoom-verso-punto + clamp) + stato `{k,tx,ty}` applicato a un `<g transform>` che avvolge archi+nodi in `ThemeNetwork.tsx`.

**Tech Stack:** React+TS, SVG (d3-force già presente, immutato).

## Global Constraints
- Frontend-only, NESSUNA nuova dipendenza (no d3-zoom); nessun cambio backend.
- Il layout d3-force NON si ricalcola per zoom/pan (solo `transform` sul `<g>`).
- Zoom clamp **0.4×–4×**. Tooltip/hover/toggle-sottotemi/colori/sotto-nodi INVARIATI.
- Frontend: NIENTE component-test (no jsdom) → si testa SOLO `zoomAt` (puro). Verifica = `npx vitest run` + `npm run build`.
- Wheel con `preventDefault`: usare listener NATIVO `{ passive: false }` in `useEffect` sul ref dell'svg (React onWheel può essere passivo).
- Frontend: `cd frontend && npx vitest run && npm run build`.
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `frontend/src/lib/graphZoom.ts` (NUOVO) + `graphZoom.test.ts`.
- `frontend/src/components/themes/ThemeNetwork.tsx` — zoom/pan + bottoni.

---

### Task 1: helper puro `zoomAt` + test

**Files:**
- Create: `frontend/src/lib/graphZoom.ts`
- Test: `frontend/src/lib/graphZoom.test.ts`

**Interfaces:**
- Produces: `interface ZoomView { k: number; tx: number; ty: number }`; `zoomAt(v: ZoomView, factor: number, px: number, py: number, min?, max?) : ZoomView`.

- [ ] **Step 1: test** — crea `frontend/src/lib/graphZoom.test.ts`:
```ts
import { expect, test } from "vitest";
import { zoomAt } from "./graphZoom";

test("zoomAt keeps the point under the cursor fixed", () => {
  const out = zoomAt({ k: 1, tx: 0, ty: 0 }, 2, 100, 100);
  expect(out).toEqual({ k: 2, tx: -100, ty: -100 });
  // il punto (100,100) resta fisso: tx + 100*k === 100
  expect(out.tx + 100 * out.k).toBe(100);
  expect(out.ty + 100 * out.k).toBe(100);
});

test("zoomAt clamps k to [0.4, 4]", () => {
  expect(zoomAt({ k: 1, tx: 0, ty: 0 }, 100, 0, 0).k).toBe(4);
  expect(zoomAt({ k: 1, tx: 0, ty: 0 }, 0.01, 0, 0).k).toBe(0.4);
});

test("zoomAt uses the clamped scale for translation (no drift at the max)", () => {
  const out = zoomAt({ k: 1, tx: 0, ty: 0 }, 100, 50, 50); // k clampa a 4, scale=4
  expect(out.k).toBe(4);
  expect(out.tx).toBe(50 - 50 * 4); // -150
});
```

- [ ] **Step 2: esegui → fallisce (modulo assente)**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/lib/graphZoom.test.ts`
Expected: FAIL (cannot resolve `./graphZoom`).

- [ ] **Step 3: implementa** — crea `frontend/src/lib/graphZoom.ts`:
```ts
export interface ZoomView { k: number; tx: number; ty: number }

export function zoomAt(v: ZoomView, factor: number, px: number, py: number, min = 0.4, max = 4): ZoomView {
  const k = Math.min(max, Math.max(min, v.k * factor));
  const scale = k / v.k; // rapporto reale dopo il clamp → nessun drift ai limiti
  return { k, tx: px - (px - v.tx) * scale, ty: py - (py - v.ty) * scale };
}
```

- [ ] **Step 4: esegui → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run src/lib/graphZoom.test.ts`
Expected: PASS (3 test).

- [ ] **Step 5: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/lib/graphZoom.ts frontend/src/lib/graphZoom.test.ts
git commit -m "$(printf 'feat(themes): helper puro zoomAt (zoom-verso-punto + clamp) per il grafo\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: zoom/pan + bottoni in `ThemeNetwork.tsx`

**Files:**
- Modify: `frontend/src/components/themes/ThemeNetwork.tsx` (sostituisci l'intero file)

**Interfaces:**
- Consumes: `zoomAt`, `ZoomView` (Task 1).

- [ ] **Step 1: sostituisci l'intero `frontend/src/components/themes/ThemeNetwork.tsx`** con:
```tsx
import { useEffect, useMemo, useRef, useState } from "react";
import { forceSimulation, forceManyBody, forceLink, forceCenter, forceCollide } from "d3-force";
import { AnalyticsFilters, ThemeNetwork as TN, fetchThemeNetwork } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { sentimentColor } from "@/lib/sentimentColor";
import { postTypeLabel } from "@/lib/postTypeLabel";
import { zoomAt, ZoomView } from "@/lib/graphZoom";

const W = 640, H = 440;
const radius = (v: number, vmax: number) => 5 + Math.sqrt(v) / Math.sqrt(Math.max(1, vmax)) * 26;

export function ThemeNetwork({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [state, setState] = useState<{ loading: boolean; data?: TN; error?: boolean }>({ loading: false });
  const [hover, setHover] = useState<string | null>(null);
  const [showSub, setShowSub] = useState(false);
  const [view, setView] = useState<ZoomView>({ k: 1, tx: 0, ty: 0 });
  const svgRef = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number } | null>(null);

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

  // wheel-zoom con listener nativo non-passivo (React onWheel può essere passivo → preventDefault ignorato)
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = svg.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * W;
      const y = ((e.clientY - r.top) / r.height) * H;
      setView((v) => zoomAt(v, e.deltaY < 0 ? 1.1 : 1 / 1.1, x, y));
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [layout]);

  function onPointerDown(e: React.PointerEvent) {
    drag.current = { x: e.clientX, y: e.clientY };
    svgRef.current?.setPointerCapture(e.pointerId);
  }
  function onPointerMove(e: React.PointerEvent) {
    if (!drag.current || !svgRef.current) return;
    const r = svgRef.current.getBoundingClientRect();
    const dx = ((e.clientX - drag.current.x) / r.width) * W;
    const dy = ((e.clientY - drag.current.y) / r.height) * H;
    drag.current = { x: e.clientX, y: e.clientY };
    setView((v) => ({ ...v, tx: v.tx + dx, ty: v.ty + dy }));
  }
  function onPointerUp() { drag.current = null; }

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          Rete dei temi
          <InfoHint text="Ogni nodo è un tema (dimensione = volume, colore = sentiment). Un arco collega due temi discussi insieme (spessore = quante discussioni li toccano entrambi). Attiva 'Mostra sottotemi' per vedere le keyword che compongono ciascun tema. Usa rotella/bottoni per zoomare e trascina per spostarti." />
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
              <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ maxHeight: 460, touchAction: "none", cursor: drag.current ? "grabbing" : "grab" }}
                onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerLeave={onPointerUp}>
                <g transform={`translate(${view.tx},${view.ty}) scale(${view.k})`}>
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
                </g>
              </svg>
              <div className="absolute right-2 top-2 flex flex-col gap-1">
                <button type="button" aria-label="Zoom avanti" onClick={() => setView((v) => zoomAt(v, 1.3, W / 2, H / 2))}
                  className="grid h-6 w-6 place-items-center rounded border border-border bg-background text-sm hover:bg-muted">+</button>
                <button type="button" aria-label="Zoom indietro" onClick={() => setView((v) => zoomAt(v, 1 / 1.3, W / 2, H / 2))}
                  className="grid h-6 w-6 place-items-center rounded border border-border bg-background text-sm hover:bg-muted">−</button>
                <button type="button" aria-label="Reimposta zoom" onClick={() => setView({ k: 1, tx: 0, ty: 0 })}
                  className="grid h-6 w-6 place-items-center rounded border border-border bg-background text-[11px] hover:bg-muted">⟳</button>
              </div>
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

- [ ] **Step 2: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test verdi (esistenti + graphZoom) + build OK (tsc: `zoomAt`/`ZoomView` risolti, ref/handler tipati, JSX valido).

- [ ] **Step 3: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/components/themes/ThemeNetwork.tsx
git commit -m "$(printf 'feat(themes): zoom (rotella/bottoni) e pan (trascinamento) sul grafo rete-temi\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** `zoomAt` puro + test → Task 1; `<g transform>` + wheel (nativo non-passivo) + pan drag + bottoni +/−/reset + clamp → Task 2; tooltip/hover/toggle/layout invariati (il `<g transform>` avvolge solo il contenuto; il tooltip resta div assoluto fuori dall'svg). Fuori scope (pinch/d3-zoom/persistenza) NON in alcun task ✓.

**Placeholder scan:** codice completo per helper, test e intero componente. Nessun "TBD".

**Type consistency:** `zoomAt(v,factor,px,py)`/`ZoomView` (Task 1) ↔ uso in ThemeNetwork (wheel/bottoni); `view={k,tx,ty}` nel `transform`; handler pointer tipati `React.PointerEvent`; svgRef `useRef<SVGSVGElement>`.

**Rischi:** (a) wheel passivo → listener nativo `{passive:false}` in useEffect keyed `[layout]` (ri-binda quando l'svg monta/cambia). (b) pan: `setPointerCapture` sull'svg + `drag` in ref (no re-render per move-tracking); `onPointerLeave` resetta. (c) il layout d3-force NON si ricalcola su zoom/pan (view è stato separato, non nel dep del useMemo layout). (d) `touchAction:"none"` sull'svg per evitare scroll/gesture del browser durante pan. (e) clamp 0.4–4 in `zoomAt`; reset riporta a k=1/0,0. (f) hover sui nodi resta (onMouseEnter) e funziona quando non si trascina.

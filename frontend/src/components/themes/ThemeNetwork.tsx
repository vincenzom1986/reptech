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
                <input type="checkbox" checked={showSub} onChange={(e) => onToggleSub(e.target.checked)} />
                Mostra sottotemi{subLoading ? " …" : ""}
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

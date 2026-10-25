import { useEffect, useMemo, useRef, useState } from "react";
import { forceSimulation, forceManyBody, forceLink, forceCenter, forceCollide, forceX, forceY } from "d3-force";
import { AnalyticsFilters, ThemeNetwork as TN, fetchThemeNetwork } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { sentimentColor } from "@/lib/sentimentColor";
import { postTypeLabel } from "@/lib/postTypeLabel";
import { zoomAt, ZoomView } from "@/lib/graphZoom";
import { wrapLabel } from "@/lib/wrapLabel";
import { formatInt } from "@/lib/formatNumber";

const W = 1000, H = 540;
const radius = (v: number, vmax: number) => 10 + Math.sqrt(v) / Math.sqrt(Math.max(1, vmax)) * 44;

// Etichetta multi-riga centrata su (x,y) con alone bianco (paint-order:stroke) →
// leggibile sopra bolle, archi e sfondo qualunque sia il colore.
function NodeLabel({ lines, x, y, fontSize, weight = 600 }: { lines: string[]; x: number; y: number; fontSize: number; weight?: number }) {
  const lh = fontSize + 2;
  return (
    <text x={x} y={y} textAnchor="middle" fontSize={fontSize} fontWeight={weight}
      fill="hsl(var(--foreground))" stroke="white" strokeWidth={3.25} strokeLinejoin="round"
      style={{ paintOrder: "stroke", pointerEvents: "none" }}>
      {lines.map((l, i) => <tspan key={i} x={x} dy={i === 0 ? 0 : lh}>{l}</tspan>)}
    </text>
  );
}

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
    // Sottotemi per tema (top per volume) → mostrati nel tooltip del tema.
    const subsByTheme: Record<string, string[]> = {};
    d.subnodes.forEach((s) => { (subsByTheme[s.theme_id] ||= []).push(s.label); });
    const nodes: any[] = d.nodes.map((n) => ({ ...n, kind: "theme", x: W / 2, y: H / 2 }));
    const links: any[] = d.edges.map((e) => ({ ...e }));
    if (showSub) {
      d.subnodes.forEach((s) => nodes.push({ ...s, kind: "sub", x: W / 2, y: H / 2 }));
      d.subedges.forEach((e) => links.push({ ...e, sub: true }));
    }
    const sim = forceSimulation(nodes)
      .force("charge", forceManyBody().strength((n: any) => (n.kind === "sub" ? -60 : -900)))
      .force("link", forceLink(links).id((n: any) => n.id)
        .distance((l: any) => (l.sub ? 46 : 200)).strength((l: any) => (l.sub ? 0.5 : 0.16)))
      .force("center", forceCenter(W / 2, H / 2))
      .force("collide", forceCollide().radius((n: any) => (n.kind === "sub" ? 10 : radius(n.volume, vmax) + 30)))
      .force("x", forceX(W / 2).strength(0.015))
      .force("y", forceY(H / 2).strength(0.03))
      .stop();
    for (let i = 0; i < 320; i++) sim.tick();
    return { nodes, links, vmax, wmax, degree, themeColor, themeName, subsByTheme };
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
        <CardTitle className="flex items-center gap-1.5 text-lg font-semibold">
          Rete dei temi
          <InfoHint text="Ogni nodo è un tema (dimensione = volume, colore = sentiment). Un arco collega due temi discussi insieme (spessore = quante discussioni li toccano entrambi). Attiva 'Mostra sottotemi' per vedere le keyword che compongono ciascun tema; passa il mouse su un tema per leggerne i sottotemi. Usa rotella/bottoni per zoomare e trascina per spostarti." />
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
              <svg ref={svgRef} viewBox={`0 0 ${W} ${H}`} className="w-full rounded-lg bg-muted/20"
                style={{ height: "min(64vh, 620px)", touchAction: "none", cursor: drag.current ? "grabbing" : "grab" }}
                onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerLeave={onPointerUp}>
                <g transform={`translate(${view.tx},${view.ty}) scale(${view.k})`}>
                  {layout.links.map((l: any, i: number) => (
                    <line key={i} x1={l.source.x} y1={l.source.y} x2={l.target.x} y2={l.target.y}
                      stroke="hsl(var(--muted-foreground))" strokeOpacity={l.sub ? 0.18 : 0.28}
                      strokeWidth={l.sub ? 1 : 1 + (l.weight / layout.wmax) * 5} />
                  ))}
                  {/* Sotto-nodi (keyword): sotto ai temi. Etichetta se hover diretto o hover del tema padre. */}
                  {layout.nodes.filter((n: any) => n.kind === "sub").map((n: any) => {
                    const showLabel = hover === n.id || hover === n.theme_id;
                    return (
                      <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                        <circle cx={n.x} cy={n.y} r={5} fill={layout.themeColor[n.theme_id] || "hsl(var(--muted-foreground))"} fillOpacity={0.6} stroke="white" strokeWidth={0.75} />
                        {showLabel && <NodeLabel lines={[n.label]} x={n.x} y={n.y - 9} fontSize={9} weight={500} />}
                      </g>
                    );
                  })}
                  {/* Temi: bolle grandi, etichetta dentro se la bolla è grande, altrimenti sotto. */}
                  {layout.nodes.filter((n: any) => n.kind === "theme").map((n: any) => {
                    const r = radius(n.volume, layout.vmax);
                    const iso = state.data!.stats.isolated.includes(n.id);
                    // Dentro la bolla SOLO se il nome ci sta intero (niente troncamento);
                    // altrimenti sotto, dove c'è spazio orizzontale per 2 righe da 24.
                    const insideLines = wrapLabel(n.name, Math.max(8, Math.floor(r * 0.32)), 2);
                    const inside = r >= 38 && !insideLines.some((l) => l.includes("…"));
                    const lines = inside ? insideLines : wrapLabel(n.name, 24, 2);
                    const lh = 13;
                    const labelY = inside ? n.y - ((lines.length - 1) * lh) / 2 + 4 : n.y + r + 13;
                    return (
                      <g key={n.id} onMouseEnter={() => setHover(n.id)} onMouseLeave={() => setHover(null)} style={{ cursor: "default" }}>
                        <circle cx={n.x} cy={n.y} r={r} fill={sentimentColor(n.sentiment_score)} fillOpacity={0.82}
                          stroke={iso ? "hsl(var(--muted-foreground))" : "white"} strokeWidth={iso ? 1.25 : 2} strokeDasharray={iso ? "3 2" : undefined} />
                        <NodeLabel lines={lines} x={n.x} y={labelY} fontSize={11} />
                      </g>
                    );
                  })}
                </g>
              </svg>
              <div className="absolute right-2 top-2 flex flex-col gap-1">
                <button type="button" aria-label="Zoom avanti" onClick={() => setView((v) => zoomAt(v, 1.3, W / 2, H / 2))}
                  className="grid h-7 w-7 place-items-center rounded border border-border bg-background text-sm hover:bg-muted">+</button>
                <button type="button" aria-label="Zoom indietro" onClick={() => setView((v) => zoomAt(v, 1 / 1.3, W / 2, H / 2))}
                  className="grid h-7 w-7 place-items-center rounded border border-border bg-background text-sm hover:bg-muted">−</button>
                <button type="button" aria-label="Reimposta zoom" onClick={() => setView({ k: 1, tx: 0, ty: 0 })}
                  className="grid h-7 w-7 place-items-center rounded border border-border bg-background text-[11px] hover:bg-muted">⟳</button>
              </div>
              {hover && (() => {
                const n = layout.nodes.find((x: any) => x.id === hover);
                if (!n) return null;
                if (n.kind === "sub") {
                  return (
                    <div className="pointer-events-none absolute left-2 top-2 max-w-[18rem] rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
                      <div className="font-medium">{n.label}</div>
                      <div className="text-muted-foreground">Sottotema di {layout.themeName[n.theme_id]}</div>
                      <div className="text-muted-foreground">Volume: {formatInt(n.volume)}</div>
                    </div>
                  );
                }
                const subs = layout.subsByTheme[n.id];
                return (
                  <div className="pointer-events-none absolute left-2 top-2 max-w-[20rem] rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
                    <div className="font-medium">{n.name}</div>
                    <div className="text-muted-foreground">Volume: {formatInt(n.volume)} · Reach: {formatInt(n.reach)}</div>
                    <div className="text-muted-foreground">Temi connessi: {layout.degree[n.id] || 0}</div>
                    {subs?.length > 0 && (
                      <div className="text-muted-foreground">Sottotemi: <span className="text-foreground">{subs.slice(0, 5).join(", ")}</span></div>
                    )}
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

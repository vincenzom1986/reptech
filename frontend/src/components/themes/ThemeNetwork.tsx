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
    links.forEach((l: any) => { degree[l.source.id] = (degree[l.source.id] || 0) + 1; degree[l.target.id] = (degree[l.target.id] || 0) + 1; });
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
                        stroke={iso ? "hsl(var(--muted-foreground))" : "white"} strokeWidth={iso ? 1 : 1.5} strokeDasharray={iso ? "3 2" : undefined} />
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

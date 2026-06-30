import { useState } from "react";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { AnalyticsFilters, PeakSummary, Peak, WeeklyExtremes, WeeklyPoint, fetchPeakSummary } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { pctLabel } from "@/lib/peakFormat";
import { minMax } from "@/lib/extrema";

export function VolumePeaks({ data, peaks, extremes, projectId, filters }: { data: WeeklyPoint[]; peaks: Peak[]; extremes: WeeklyExtremes | null; projectId: number; filters: AnalyticsFilters }) {
  const peakByWeek = new Map(peaks.map((p) => [p.week_start, p]));
  const ext = minMax(data, "volume", "week_start");
  const lastIdx = data.length - 1;
  const labelPos = (weekStart: string, base: "top" | "bottom"): "top" | "bottom" | "insideTopLeft" | "insideBottomLeft" | "insideTopRight" | "insideBottomRight" => {
    const i = data.findIndex((d) => d.week_start === weekStart);
    if (i === lastIdx) return base === "top" ? "insideTopLeft" : "insideBottomLeft"; // bordo destro → etichetta verso sinistra/interno
    if (i === 0) return base === "top" ? "insideTopRight" : "insideBottomRight";     // bordo sinistro → verso destra/interno
    return base;
  };
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Volume nel tempo · picchi rilevati</CardTitle></CardHeader>
      <CardContent>
        <div className="grid gap-4 md:grid-cols-[1.6fr_1fr]">
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={data} margin={{ left: -20, right: 8, top: 12 }}>
              <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <Tooltip content={({ active, label, payload }: TooltipProps<number, string>) => {
                if (!active || !payload?.length) return null;
                const ws = String(label);
                const theme = extremes && ws === extremes.max.week_start ? extremes.max.theme
                  : extremes && ws === extremes.min.week_start ? extremes.min.theme : null;
                return (
                  <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                    <div className="font-medium">{ws} · {payload[0].value}</div>
                    {theme && <div className="text-muted-foreground">Tema: {theme}</div>}
                  </div>
                );
              }} />
              <Area type="monotone" dataKey="volume" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="hsl(var(--chart) / 0.12)" />
              {data.map((d) => {
                const p = peakByWeek.get(d.week_start);
                return p ? (
                  <ReferenceDot key={d.week_start} x={d.week_start} y={d.volume} r={11}
                    fill="hsl(var(--chart))" stroke="white" strokeWidth={2}
                    label={{ value: p.label, fill: "white", fontSize: 11, fontWeight: 700 }} />
                ) : null;
              })}
              {ext.max && (
                <ReferenceDot x={ext.max.label} y={ext.max.value} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5}
                  label={{ value: `max ${ext.max.value}`, position: labelPos(ext.max.label, "top"), fill: "hsl(var(--pos))", fontSize: 10 }} />
              )}
              {ext.min && (
                <ReferenceDot x={ext.min.label} y={ext.min.value} r={5} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5}
                  label={{ value: `min ${ext.min.value}`, position: labelPos(ext.min.label, "bottom"), fill: "hsl(var(--neg))", fontSize: 10 }} />
              )}
            </AreaChart>
          </ResponsiveContainer>
          <div className="space-y-2">
            {peaks.length === 0 && extremes && (
              <>
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs font-medium text-pos">▲ Max {extremes.max.week_start} · {extremes.max.volume.toLocaleString("it-IT")}</div>
                  {extremes.max.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.max.theme}</span></div>}
                  <PeakSays projectId={projectId} weekStart={extremes.max.week_start} filters={filters} />
                </div>
                <div className="rounded-lg border border-border p-3">
                  <div className="text-xs font-medium text-neg">▼ Min {extremes.min.week_start} · {extremes.min.volume.toLocaleString("it-IT")}</div>
                  {extremes.min.theme && <div className="mt-1 text-xs text-muted-foreground">Tema: <span className="font-medium text-foreground">{extremes.min.theme}</span></div>}
                  <PeakSays projectId={projectId} weekStart={extremes.min.week_start} filters={filters} />
                </div>
              </>
            )}
            {peaks.length === 0 && !extremes && <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>}
            {peaks.map((p) => (
              <div key={p.label} className="rounded-lg border border-border p-3">
                <div className="flex items-center gap-2">
                  <span className="grid h-5 w-5 place-items-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground">{p.label}</span>
                  <span className="text-xs text-muted-foreground">{p.week_start} → {p.week_end}</span>
                  <span className="ml-auto text-sm font-semibold text-primary">{pctLabel(p.pct_vs_baseline)}</span>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">Canale trainante: <span className="font-medium text-foreground">{p.top_channel ?? "(n/d)"}</span></div>
                {p.top_theme && (
                  <div className="mt-1 text-xs text-muted-foreground">Tema del picco: <span className="font-medium text-foreground">{p.top_theme}</span></div>
                )}
                <PeakSays projectId={projectId} weekStart={p.week_start} filters={filters} />
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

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

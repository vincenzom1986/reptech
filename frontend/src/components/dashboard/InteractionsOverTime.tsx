import { useState } from "react";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { AnalyticsFilters, InteractionPeak, InteractionWeekPoint, fetchInteractionPeak } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { minMax } from "@/lib/extrema";
import { PeakTopPost } from "./PeakTopPost";
import { weekRange } from "@/lib/weekRange";
import { formatInt } from "@/lib/formatNumber";

export function InteractionsOverTime({ data, projectId, filters, onFilter }: { data: InteractionWeekPoint[]; projectId: number; filters: AnalyticsFilters; onFilter?: (patch: Partial<AnalyticsFilters>) => void }) {
  const ext = minMax(data, "interactions", "week_start");
  const peakWeek = ext.max?.label ?? null;
  const [peak, setPeak] = useState<InteractionPeak | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const peakKey = peakWeek ? `${projectId}:${peakWeek}:${JSON.stringify(filters)}` : null;
  const visiblePeak = loadedKey === peakKey ? peak : null;

  function loadPeak() {
    if (!peakWeek || !peakKey) return;
    setLoading(true);
    setError(false);
    fetchInteractionPeak(projectId, peakWeek, filters)
      .then((p) => {
        setPeak(p);
        setLoadedKey(peakKey);
      })
      .catch(() => {
        setPeak(null);
        setLoadedKey(peakKey);
        setError(true);
      })
      .finally(() => setLoading(false));
  }

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-lg font-semibold">Interazioni nel tempo</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart
                data={data}
                margin={{ left: -20, right: 8, top: 12 }}
                onClick={(e) => {
                  if (!onFilter || !e?.activeLabel) return;
                  const ws = String(e.activeLabel);
                  const { from, to } = weekRange(ws);
                  const isActive = filters.from === from && filters.to === to;
                  onFilter(isActive ? { from: undefined, to: undefined } : { from, to });
                }}
                style={onFilter ? { cursor: "pointer" } : undefined}
              >
                <defs>
                  <linearGradient id="gradInter" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="hsl(var(--chart))" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="hsl(var(--chart))" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <YAxis fontSize={11} width={52} tickFormatter={(v: number) => formatInt(v)} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <Tooltip content={({ active, label, payload }: TooltipProps<number, string>) => {
                  if (!active || !payload?.length) return null;
                  return (
                    <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
                      <div className="font-medium">{String(label)}</div>
                      <div className="text-muted-foreground">{formatInt(Number(payload[0].value))} interazioni</div>
                    </div>
                  );
                }} />
                <Area type="monotone" dataKey="interactions" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="url(#gradInter)" dot={false} />
                {ext.max && (
                  <ReferenceDot x={ext.max.label} y={ext.max.value} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5}
                    label={{ value: `max ${formatInt(ext.max.value)}`, position: "top", fill: "hsl(var(--pos))", fontSize: 10 }} />
                )}
              </AreaChart>
            </ResponsiveContainer>
            {peakWeek && !visiblePeak && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border p-3 text-xs">
                <div className="min-w-0 flex-1">
                  <div className="font-medium">Picco interazioni: {peakWeek}</div>
                  <div className="text-muted-foreground">Il post rappresentativo viene caricato solo su richiesta.</div>
                  {error && <div className="mt-1 text-destructive">Dettaglio non disponibile.</div>}
                </div>
                <button onClick={loadPeak} disabled={loading}
                  className="shrink-0 whitespace-nowrap rounded-md border border-border px-2 py-1 font-medium hover:bg-muted disabled:opacity-50">
                  {loading ? "Carico..." : "Mostra post del picco"}
                </button>
              </div>
            )}
            {visiblePeak && peakWeek && (
              <div className="mt-3 rounded-lg border border-border p-3 text-xs">
                <div className="font-medium">Picco: {peakWeek} · {formatInt(visiblePeak.total)} interazioni</div>
                <div className="mt-1 text-muted-foreground">
                  Like {formatInt(visiblePeak.likes)} · Commenti {formatInt(visiblePeak.comments)} · Condivisioni {formatInt(visiblePeak.shares)}
                </div>
                <PeakTopPost post={visiblePeak.top_post} nPosts={visiblePeak.n_posts} />
                {visiblePeak.theme && (
                  <div className="mt-1 text-muted-foreground">
                    Tema: <span className="font-medium text-foreground">{visiblePeak.theme}</span>
                    {visiblePeak.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{visiblePeak.subtheme}</span></>}
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

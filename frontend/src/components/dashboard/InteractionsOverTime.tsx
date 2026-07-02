import { useEffect, useState } from "react";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { AnalyticsFilters, InteractionPeak, InteractionWeekPoint, fetchInteractionPeak } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { minMax } from "@/lib/extrema";

export function InteractionsOverTime({ data, projectId, filters }: { data: InteractionWeekPoint[]; projectId: number; filters: AnalyticsFilters }) {
  const ext = minMax(data, "interactions", "week_start");
  const peakWeek = ext.max?.label ?? null;
  const [peak, setPeak] = useState<InteractionPeak | null>(null);
  useEffect(() => {
    if (!peakWeek) { setPeak(null); return; }
    let alive = true;
    fetchInteractionPeak(projectId, peakWeek, filters)
      .then((p) => { if (alive) setPeak(p); })
      .catch(() => { if (alive) setPeak(null); });
    return () => { alive = false; };
  }, [projectId, peakWeek, JSON.stringify(filters)]);
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Interazioni nel tempo</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>
        ) : (
          <>
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={data} margin={{ left: -20, right: 8, top: 12 }}>
                <defs>
                  <linearGradient id="gradInter" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="hsl(var(--chart))" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="hsl(var(--chart))" stopOpacity={0.05} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
                <Tooltip content={({ active, label, payload }: TooltipProps<number, string>) => {
                  if (!active || !payload?.length) return null;
                  return (
                    <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                      <div className="font-medium">{String(label)}</div>
                      <div className="text-muted-foreground">{Number(payload[0].value).toLocaleString("it-IT")} interazioni</div>
                    </div>
                  );
                }} />
                <Area type="monotone" dataKey="interactions" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="url(#gradInter)" dot={false} />
                {ext.max && (
                  <ReferenceDot x={ext.max.label} y={ext.max.value} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5}
                    label={{ value: `max ${ext.max.value.toLocaleString("it-IT")}`, position: "top", fill: "hsl(var(--pos))", fontSize: 10 }} />
                )}
              </AreaChart>
            </ResponsiveContainer>
            {peak && peakWeek && (
              <div className="mt-3 rounded-lg border border-border p-3 text-xs">
                <div className="font-medium">Picco: {peakWeek} · {peak.total.toLocaleString("it-IT")} interazioni</div>
                <div className="mt-1 text-muted-foreground">
                  Like {peak.likes.toLocaleString("it-IT")} · Commenti {peak.comments.toLocaleString("it-IT")} · Condivisioni {peak.shares.toLocaleString("it-IT")}
                </div>
                {peak.top_post ? (
                  <div className="mt-1">
                    Post più interagito: <span className="font-medium">{peak.top_post.author_handle}</span> — «{peak.top_post.text}» · {peak.top_post.interactions.toLocaleString("it-IT")} interazioni ({peak.top_post.share_pct}% del totale)
                    {peak.top_post.url && (
                      <> · <a href={peak.top_post.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">apri</a></>
                    )}
                  </div>
                ) : (
                  <div className="mt-1 text-sm text-muted-foreground">
                    Nessun post interagito nel picco
                  </div>
                )}
                {peak.theme && (
                  <div className="mt-1 text-muted-foreground">
                    Tema: <span className="font-medium text-foreground">{peak.theme}</span>
                    {peak.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{peak.subtheme}</span></>}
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

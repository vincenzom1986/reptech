import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Peak, WeeklyPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { pctLabel } from "@/lib/peakFormat";

export function VolumePeaks({ data, peaks }: { data: WeeklyPoint[]; peaks: Peak[] }) {
  const peakByWeek = new Map(peaks.map((p) => [p.week_start, p]));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Volume nel tempo · picchi rilevati</CardTitle></CardHeader>
      <CardContent>
        <div className="grid gap-4 md:grid-cols-[1.6fr_1fr]">
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={data} margin={{ left: -20, right: 8, top: 12 }}>
              <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
              <Area type="monotone" dataKey="volume" stroke="hsl(var(--chart))" strokeWidth={2.5} fill="hsl(var(--chart) / 0.12)" />
              {data.map((d) => {
                const p = peakByWeek.get(d.week_start);
                return p ? (
                  <ReferenceDot key={d.week_start} x={d.week_start} y={d.volume} r={11}
                    fill="hsl(var(--chart))" stroke="white" strokeWidth={2}
                    label={{ value: p.label, fill: "white", fontSize: 11, fontWeight: 700 }} />
                ) : null;
              })}
            </AreaChart>
          </ResponsiveContainer>
          <div className="space-y-2">
            {peaks.length === 0 && <p className="text-sm text-muted-foreground">Nessun picco rilevato nel periodo.</p>}
            {peaks.map((p) => (
              <div key={p.label} className="rounded-lg border border-border p-3">
                <div className="flex items-center gap-2">
                  <span className="grid h-5 w-5 place-items-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground">{p.label}</span>
                  <span className="text-xs text-muted-foreground">{p.week_start} → {p.week_end}</span>
                  <span className="ml-auto text-sm font-semibold text-primary">{pctLabel(p.pct_vs_baseline)}</span>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">Canale trainante: <span className="font-medium text-foreground">{p.top_channel ?? "(n/d)"}</span></div>
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

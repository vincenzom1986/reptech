import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SentimentExtremes, SentimentWeekPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function SentimentOverTime({ data, extremes }: { data: SentimentWeekPoint[]; extremes: SentimentExtremes | null }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment nel tempo</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <AreaChart data={data} margin={{ left: -20, right: 8, top: 4 }}>
            <defs>
              <linearGradient id="gradPos" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--pos))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--pos))" stopOpacity={0.08} />
              </linearGradient>
              <linearGradient id="gradNeu" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--neu))" stopOpacity={0.5} />
                <stop offset="100%" stopColor="hsl(var(--neu))" stopOpacity={0.08} />
              </linearGradient>
              <linearGradient id="gradNeg" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--neg))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--neg))" stopOpacity={0.08} />
              </linearGradient>
            </defs>
            <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip content={({ active, label, payload }: { active?: boolean; label?: string; payload?: { value?: number; name?: string; color?: string }[] }) => {
              if (!active || !payload?.length) return null;
              const ws = String(label);
              const isNeg = !!extremes && ws === extremes.negative.week_start;
              const isPos = !!extremes && ws === extremes.positive.week_start;
              const peakTheme = isNeg ? extremes!.negative.theme : isPos ? extremes!.positive.theme : null;
              return (
                <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                  <div className="font-medium">{ws}</div>
                  {payload.map((p, i) => <div key={p.name || i} style={{ color: p.color }}>{p.name}: {p.value}</div>)}
                  {isNeg && <div className="mt-0.5 font-medium text-neg">▼ Picco negativi · Tema: {peakTheme ?? "—"}</div>}
                  {isPos && <div className="mt-0.5 font-medium text-pos">▲ Picco positivi · Tema: {peakTheme ?? "—"}</div>}
                </div>
              );
            }} />
            <Area type="monotone" dataKey="positive" stackId="1" stroke="hsl(var(--pos))" fill="url(#gradPos)" strokeWidth={1.5} dot={false} name="Positivi" />
            <Area type="monotone" dataKey="neutral" stackId="1" stroke="hsl(var(--neu))" fill="url(#gradNeu)" strokeWidth={1.5} dot={false} name="Neutri" />
            <Area type="monotone" dataKey="negative" stackId="1" stroke="hsl(var(--neg))" fill="url(#gradNeg)" strokeWidth={1.5} dot={false} name="Negativi" />
            {extremes && <ReferenceDot x={extremes.positive.week_start} y={extremes.positive.count} r={6} fill="hsl(var(--pos))" stroke="white" strokeWidth={2} />}
            {extremes && <ReferenceDot x={extremes.negative.week_start} y={extremes.negative.count} r={6} fill="hsl(var(--neg))" stroke="white" strokeWidth={2} />}
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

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
            <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip content={({ active, label, payload }: { active?: boolean; label?: string; payload?: { value?: number; name?: string; color?: string }[] }) => {
              if (!active || !payload?.length) return null;
              const ws = String(label);
              const theme = extremes && ws === extremes.positive.week_start ? extremes.positive.theme
                : extremes && ws === extremes.negative.week_start ? extremes.negative.theme : null;
              return (
                <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                  <div className="font-medium">{ws}</div>
                  {payload.map((p, i) => <div key={p.name || i} style={{ color: p.color }}>{p.name}: {p.value}</div>)}
                  {theme && <div className="mt-0.5 text-muted-foreground">Tema: {theme}</div>}
                </div>
              );
            }} />
            <Area type="monotone" dataKey="positive" stackId="1" stroke="hsl(var(--pos))" fill="hsl(var(--pos))" fillOpacity={0.35} strokeWidth={1.5} dot={false} name="Positivi" />
            <Area type="monotone" dataKey="neutral" stackId="1" stroke="hsl(var(--neu))" fill="hsl(var(--neu))" fillOpacity={0.35} strokeWidth={1.5} dot={false} name="Neutri" />
            <Area type="monotone" dataKey="negative" stackId="1" stroke="hsl(var(--neg))" fill="hsl(var(--neg))" fillOpacity={0.35} strokeWidth={1.5} dot={false} name="Negativi" />
            {extremes && <ReferenceDot x={extremes.positive.week_start} y={extremes.positive.count} r={5} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5} />}
            {extremes && <ReferenceDot x={extremes.negative.week_start} y={extremes.negative.count} r={5} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5} />}
          </AreaChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

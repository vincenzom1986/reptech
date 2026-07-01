import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis, YAxis } from "recharts";
import { InteractionWeekPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { minMax } from "@/lib/extrema";

export function InteractionsOverTime({ data }: { data: InteractionWeekPoint[] }) {
  const ext = minMax(data, "interactions", "week_start");
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Interazioni nel tempo</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nessun dato nel periodo.</p>
        ) : (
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
        )}
      </CardContent>
    </Card>
  );
}

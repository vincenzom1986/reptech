import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";

const TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos",
  down: "bg-neg/15 text-neg",
  flat: "bg-muted text-muted-foreground",
};

export function IndexCard({
  title, value, series, subtitle, footnotes, delta,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[]; delta?: number | null;
}) {
  const d = deltaLabel(delta ?? null);
  return (
    <Card>
      <CardContent className="p-5">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
        <div className="mt-1 flex items-center gap-2">
          <div className="text-3xl font-bold tracking-tight">{value.toFixed(1)}</div>
          {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONE[d.tone]}`} title="vs periodo precedente">{d.text}</span>}
        </div>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        <div className="mt-3 h-32">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ left: 4, right: 8, top: 4 }}>
              <XAxis dataKey="date" fontSize={10} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" minTickGap={24} />
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-600">{f}</p>)}
      </CardContent>
    </Card>
  );
}

import { Line, LineChart, ResponsiveContainer } from "recharts";
import { SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";

export function IndexCard({
  title, value, series, subtitle, footnotes,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
}) {
  return (
    <Card>
      <CardContent className="p-5">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
        <div className="mt-1 text-3xl font-bold tracking-tight">{value.toFixed(1)}</div>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        <div className="mt-2 h-12">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series}>
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-600">{f}</p>)}
      </CardContent>
    </Card>
  );
}

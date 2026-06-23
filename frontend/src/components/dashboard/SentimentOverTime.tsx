import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { SentimentWeekPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function SentimentOverTime({ data }: { data: SentimentWeekPoint[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment nel tempo</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <LineChart data={data} margin={{ left: -20, right: 8, top: 4 }}>
            <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
            <Line type="monotone" dataKey="positive" stroke="hsl(var(--pos))" strokeWidth={2} dot={false} name="Positivi" />
            <Line type="monotone" dataKey="neutral" stroke="hsl(var(--neu))" strokeWidth={2} dot={false} name="Neutri" />
            <Line type="monotone" dataKey="negative" stroke="hsl(var(--neg))" strokeWidth={2} dot={false} name="Negativi" />
          </LineChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

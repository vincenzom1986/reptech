import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { AnalyticsOverview } from "@/api";
import { sentimentChartData } from "@/dashboardData";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const COLORS: Record<string, string> = {
  Positivo: "hsl(var(--pos))", Neutro: "hsl(var(--neu))", Negativo: "hsl(var(--neg))", "N/D": "hsl(var(--muted))",
};

export function SentimentChart({ summary }: { summary: Pick<AnalyticsOverview, "sentiment_breakdown"> }) {
  const data = sentimentChartData(summary);
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius={42} outerRadius={70} paddingAngle={2} label>
              {data.map((d) => <Cell key={d.name} fill={COLORS[d.name] ?? "hsl(var(--muted))"} />)}
            </Pie>
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
          </PieChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

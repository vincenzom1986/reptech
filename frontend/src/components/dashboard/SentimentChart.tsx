import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { AnalyticsOverview } from "@/api";
import { sentimentChartData } from "@/dashboardData";
import type { PostsSentiment } from "@/lib/postsQuery";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatInt } from "@/lib/formatNumber";

const COLORS: Record<string, string> = {
  Positivo: "hsl(var(--pos))", Neutro: "hsl(var(--neu))", Negativo: "hsl(var(--neg))", "N/D": "hsl(var(--muted))",
};

const SLICE_SENTIMENT: Record<string, PostsSentiment> = { Positivo: "pos", Neutro: "neu", Negativo: "neg" };

export function SentimentChart({ summary, onSelect }: {
  summary: Pick<AnalyticsOverview, "sentiment_breakdown">; onSelect?: (s: PostsSentiment) => void;
}) {
  const data = sentimentChartData(summary);
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-base font-medium">Sentiment</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie data={data} dataKey="value" nameKey="name" innerRadius={42} outerRadius={70} paddingAngle={2} label={(e: { value?: number }) => formatInt(Number(e.value ?? 0))}
              onClick={(slice) => { const s = SLICE_SENTIMENT[String(slice?.name ?? "")]; if (s && onSelect) onSelect(s); }}>
              {data.map((d) => (
                <Cell key={d.name} fill={COLORS[d.name] ?? "hsl(var(--muted))"}
                  style={{ cursor: onSelect && SLICE_SENTIMENT[d.name] ? "pointer" : undefined }} />
              ))}
            </Pie>
            <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
          </PieChart>
        </ResponsiveContainer>
        {onSelect && <p className="mt-1 text-center text-[11px] text-muted-foreground">Clicca una fetta per vedere i post.</p>}
      </CardContent>
    </Card>
  );
}

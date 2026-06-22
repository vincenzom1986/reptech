import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { AnalyticsSummary } from "../../api";
import { sentimentChartData } from "../../dashboardData";

const COLORS: Record<string, string> = {
  Positivo: "#16a34a", Neutro: "#9ca3af", Negativo: "#dc2626", "N/D": "#d1d5db",
};

export function SentimentChart({ summary }: { summary: AnalyticsSummary }) {
  const data = sentimentChartData(summary);
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Sentiment</h3>
      <ResponsiveContainer width="100%" height={200}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" outerRadius={70} label>
            {data.map((d) => (
              <Cell key={d.name} fill={COLORS[d.name] ?? "#999"} />
            ))}
          </Pie>
          <Tooltip />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}

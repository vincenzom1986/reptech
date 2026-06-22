import { Line, LineChart, ResponsiveContainer } from "recharts";
import { SeriesPoint } from "../../api";

export function IndexCard({
  title, value, series, subtitle, footnotes,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
}) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold text-sm">{title}</h3>
      <div className="text-3xl font-bold my-1">{value.toFixed(1)}</div>
      {subtitle && <p className="text-xs text-gray-500">{subtitle}</p>}
      <ResponsiveContainer width="100%" height={48}>
        <LineChart data={series}>
          <Line type="monotone" dataKey="value" stroke="#2563eb" dot={false} strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
      {footnotes && footnotes.map((f, i) => (
        <p key={i} className="text-[11px] text-amber-700">{f}</p>
      ))}
    </div>
  );
}

import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { TrendPoint } from "../../api";

export function TrendChart({ data }: { data: TrendPoint[] }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Volume nel tempo</h3>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data}>
          <XAxis dataKey="date" fontSize={11} />
          <YAxis fontSize={11} allowDecimals={false} />
          <Tooltip />
          <Line type="monotone" dataKey="volume" stroke="#2563eb" dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

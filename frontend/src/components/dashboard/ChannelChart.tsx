import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChannelPoint } from "../../api";

export function ChannelChart({ data }: { data: ChannelPoint[] }) {
  const rows = data.map((d) => ({ channel: d.channel ?? "(n/d)", volume: d.volume }));
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Canali</h3>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={rows} layout="vertical">
          <XAxis type="number" fontSize={11} allowDecimals={false} />
          <YAxis type="category" dataKey="channel" fontSize={11} width={80} />
          <Tooltip />
          <Bar dataKey="volume" fill="#2563eb" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

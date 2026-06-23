import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChannelPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ChannelChart({ data }: { data: ChannelPoint[] }) {
  const rows = data.map((d) => ({ channel: d.channel ?? "(n/d)", volume: d.volume }));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Canali</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 8 }}>
            <XAxis type="number" fontSize={11} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis type="category" dataKey="channel" fontSize={11} width={80} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip cursor={{ fill: "hsl(var(--muted))" }} contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
            <Bar dataKey="volume" fill="hsl(var(--chart))" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

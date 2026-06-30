import { ResponsiveContainer, ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip, ReferenceLine } from "recharts";
import { Theme } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";

export function ThemeBubble({ themes }: { themes: Theme[] }) {
  const points = themes
    .filter((t) => t.sentiment_score != null)
    .map((t) => ({ name: t.name, volume: t.volume, sentiment_score: t.sentiment_score as number, reach_sum: t.reach_sum }));

  if (points.length === 0) return null;

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">
          Temi: volume × sentiment × reach
          <InfoHint text="Ogni bolla è un tema. Orizzontale = volume (n. menzioni); verticale = sentiment medio (−1 negativo … +1 positivo); dimensione = reach totale. In alto a destra: temi molto discussi e positivi; in basso: negativi." />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={220}>
          <ScatterChart margin={{ left: -10, right: 12, top: 4, bottom: 4 }}>
            <XAxis
              dataKey="volume"
              type="number"
              name="Volume"
              fontSize={11}
              tickLine={false}
              axisLine={false}
              stroke="hsl(var(--muted-foreground))"
              label={{ value: "volume", position: "insideBottomRight", offset: -4, fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
            />
            <YAxis
              dataKey="sentiment_score"
              type="number"
              name="Sentiment"
              domain={[-1, 1]}
              fontSize={11}
              tickLine={false}
              axisLine={false}
              stroke="hsl(var(--muted-foreground))"
              label={{ value: "sentiment", angle: -90, position: "insideLeft", offset: 10, fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
            />
            <ZAxis dataKey="reach_sum" type="number" name="Reach" range={[40, 400]} />
            <ReferenceLine y={0} stroke="hsl(var(--muted-foreground))" strokeDasharray="3 3" strokeOpacity={0.5} />
            <Tooltip
              cursor={{ strokeDasharray: "3 3" }}
              content={({ active, payload }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0].payload as { name: string; volume: number; sentiment_score: number; reach_sum: number };
                return (
                  <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
                    <div className="font-medium">{d.name}</div>
                    <div className="text-muted-foreground">Volume: {d.volume}</div>
                    <div className="text-muted-foreground">Sentiment: {d.sentiment_score.toFixed(2)}</div>
                    <div className="text-muted-foreground">Reach: {d.reach_sum}</div>
                  </div>
                );
              }}
            />
            <Scatter data={points} fill="hsl(var(--primary))" fillOpacity={0.65} />
          </ScatterChart>
        </ResponsiveContainer>
      </CardContent>
    </Card>
  );
}

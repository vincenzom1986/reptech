import { ResponsiveContainer, ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip, ReferenceLine, LabelList } from "recharts";
import { formatInt } from "@/lib/formatNumber";
import { Theme } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { Box, pickLabelPosition, sentimentDomain, truncateLabel } from "@/lib/bubbleLabels";

const MAX_LABEL = 22;

/** Clicking a bubble (or its keyboard twin in the hidden list) opens that theme's card: `onSelect(themeId)`. */
export function ThemeBubble({ themes, onSelect }: { themes: Theme[]; onSelect?: (themeId: string) => void }) {
  const points = themes
    .filter((t) => t.sentiment_score != null)
    .map((t) => ({ id: t.id, name: t.name, volume: t.volume, sentiment_score: t.sentiment_score as number, reach_sum: t.reach_sum }))
    // dal più grande: ha la precedenza nel piazzare il nome, gli altri passano col mouse
    .sort((a, b) => b.volume - a.volume);

  if (points.length === 0) return null;

  const domain = sentimentDomain(points.map((p) => p.sentiment_score));
  // Etichette: ognuna prova sopra e poi sotto la bolla e viene saltata se urterebbe una già piazzata.
  // Recharts disegna le etichette in ordine di dato: all'indice 0 si riparte da zero.
  let placed: Box[] = [];
  const bubbleLabel = (props: { x?: number | string; y?: number | string; value?: unknown; index?: number }) => {
    if (props.index === 0) placed = [];
    const text = truncateLabel(String(props.value ?? ""), MAX_LABEL);
    const x = Number(props.x ?? 0), y = Number(props.y ?? 0);
    const pos = pickLabelPosition(placed, x, y, text, 11);
    if (!pos) return null;
    placed.push(pos.box);
    return (
      <text x={pos.x} y={pos.y} textAnchor="middle" fontSize={11} fontWeight={600}
        fill="hsl(var(--foreground))" stroke="hsl(var(--background))" strokeWidth={3} paintOrder="stroke">
        {text}
      </text>
    );
  };

  return (
    <Card className={onSelect ? "[&_.recharts-scatter-symbol]:cursor-pointer" : undefined}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5">
          Temi: volume × sentiment × reach
          <InfoHint text="Ogni bolla è un tema (i nomi compaiono dove c'è spazio; per gli altri passa col mouse). Orizzontale = volume (n. mention); verticale = sentiment medio (−1 negativo … +1 positivo); dimensione = reach totale. In alto a destra: temi molto discussi e positivi; in basso: negativi." />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={220}>
          <ScatterChart margin={{ left: -10, right: 12, top: 16, bottom: 4 }}>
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
              domain={domain}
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
                  <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
                    <div className="font-medium">{d.name}</div>
                    <div className="text-muted-foreground">Volume: {formatInt(d.volume)}</div>
                    <div className="text-muted-foreground">Sentiment: {d.sentiment_score.toFixed(2)}</div>
                    <div className="text-muted-foreground">Reach: {formatInt(d.reach_sum)}</div>
                  </div>
                );
              }}
            />
            <Scatter data={points} fill="hsl(var(--primary))" fillOpacity={0.65}
              onClick={(d: unknown) => {
                const p = d as { id?: string; payload?: { id?: string } };
                const id = p.id ?? p.payload?.id;
                if (id && onSelect) onSelect(id);
              }}>
              <LabelList dataKey="name" content={bubbleLabel} />
            </Scatter>
          </ScatterChart>
        </ResponsiveContainer>
        {onSelect && (
          <ul className="sr-only" aria-label="Temi del grafico">
            {points.map((p) => <li key={p.id}><button type="button" onClick={() => onSelect(p.id)}>Apri il tema {p.name}</button></li>)}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

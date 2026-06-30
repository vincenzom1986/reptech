import { ChannelPoint } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ChannelList({ data }: { data: ChannelPoint[] }) {
  const max = Math.max(1, ...data.map((d) => d.volume));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Mention per canale</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-sm">
          {data.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {data.map((d, i) => {
            const t = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / t) * 100}%`;
            return (
              <li key={i} className="flex items-center gap-2">
                <span className="w-28 shrink-0 truncate">{d.channel ?? "(n/d)"}</span>
                <span className="flex h-2 overflow-hidden rounded-full bg-muted" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 8 }}>
                  <span className="bg-pos" style={{ width: pct(d.sentiment.pos) }} />
                  <span className="bg-neu" style={{ width: pct(d.sentiment.neu) }} />
                  <span className="bg-neg" style={{ width: pct(d.sentiment.neg) }} />
                </span>
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">{d.volume.toLocaleString("it-IT")}</span>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

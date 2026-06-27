import { ConversationType } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { postTypeLabel } from "@/lib/postTypeLabel";

export function ConversationTypes({ data }: { data: ConversationType[] }) {
  const max = Math.max(1, ...data.map((d) => d.volume));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Tipo di conversazione</CardTitle></CardHeader>
      <CardContent>
        <ul className="space-y-2.5 text-sm">
          {data.length === 0 && <li className="text-muted-foreground">nessun dato</li>}
          {data.map((d) => {
            const tot = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / tot) * 100}%`;
            return (
              <li key={d.post_type} className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="w-32 shrink-0 truncate">{postTypeLabel(d.post_type)}</span>
                  <span className="h-2 rounded-full bg-chart" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 4 }} />
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                    {d.volume.toLocaleString("it-IT")} · {Math.round(d.share * 100)}%
                  </span>
                </div>
                <div className="ml-32 flex h-1.5 max-w-[220px] overflow-hidden rounded-full bg-muted">
                  <span className="bg-pos" style={{ width: pct(d.sentiment.pos) }} />
                  <span className="bg-neu" style={{ width: pct(d.sentiment.neu) }} />
                  <span className="bg-neg" style={{ width: pct(d.sentiment.neg) }} />
                </div>
                <div className="ml-32 text-[11px]">
                  <span className="font-medium text-pos">{Math.round((d.sentiment.pos / tot) * 100)}% pos</span>
                  <span className="text-muted-foreground"> · {Math.round((d.sentiment.neu / tot) * 100)}% neu · </span>
                  <span className="font-medium text-neg">{Math.round((d.sentiment.neg / tot) * 100)}% neg</span>
                </div>
                <div className="ml-32 text-[11px] text-muted-foreground">
                  ⌀ {d.interactions_avg} interazioni · {d.interactions_total.toLocaleString("it-IT")} tot
                </div>
              </li>
            );
          })}
        </ul>
      </CardContent>
    </Card>
  );
}

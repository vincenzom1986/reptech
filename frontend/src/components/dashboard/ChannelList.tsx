import { ChannelPoint, AnalyticsFilters } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { cn } from "@/lib/utils";

interface ChannelListProps {
  data: ChannelPoint[];
  activeChannel?: string | null;
  onFilter?: (patch: Partial<AnalyticsFilters>) => void;
}

export function ChannelList({ data, activeChannel, onFilter }: ChannelListProps) {
  const max = Math.max(1, ...data.map((d) => d.volume));
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Mention per canale</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <EmptyState title="Nessun canale" description="Importa dei dati per vedere la distribuzione per canale." />
        ) : (
        <ul className="space-y-1.5 text-sm">
          {data.map((d, i) => {
            const t = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / t) * 100}%`;
            const isActive = d.channel != null && d.channel === activeChannel;
            const handleClick = () => {
              if (d.channel == null || !onFilter) return;
              onFilter({ channel: isActive ? undefined : d.channel });
            };
            return (
              <li
                key={i}
                onClick={handleClick}
                className={cn(
                  "flex items-center gap-2 rounded px-1 transition-colors duration-150",
                  onFilter && d.channel != null && "cursor-pointer hover:bg-muted/50",
                  isActive && "bg-primary/10"
                )}
              >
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
        )}
      </CardContent>
    </Card>
  );
}

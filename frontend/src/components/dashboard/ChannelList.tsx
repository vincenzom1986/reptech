import { ChannelPoint, AnalyticsFilters } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/empty-state";
import { UNKNOWN_LABEL, type PostsSentiment } from "@/lib/postsQuery";
import { cn } from "@/lib/utils";
import { usePostsDrawer } from "./PostsDrawer";
import { formatInt } from "@/lib/formatNumber";

interface ChannelListProps {
  data: ChannelPoint[];
  activeChannel?: string | null;
  onFilter?: (patch: Partial<AnalyticsFilters>) => void;
}

const SEGMENTS: { key: "pos" | "neu" | "neg"; label: string; cls: string }[] = [
  { key: "pos", label: "positivi", cls: "bg-pos" },
  { key: "neu", label: "neutri", cls: "bg-neu" },
  { key: "neg", label: "negativi", cls: "bg-neg" },
];

export function ChannelList({ data, activeChannel, onFilter }: ChannelListProps) {
  const posts = usePostsDrawer();
  const max = Math.max(1, ...data.map((d) => d.volume));

  function openChannel(d: ChannelPoint, sentiment?: PostsSentiment) {
    const channel = d.channel ?? UNKNOWN_LABEL;
    const isActive = d.channel != null && d.channel === activeChannel;
    if (!posts) {
      // Fuori dalla Dashboard: comportamento storico, il clic filtra.
      if (d.channel != null && onFilter) onFilter({ channel: isActive ? undefined : d.channel });
      return;
    }
    const action = d.channel != null && onFilter
      ? {
          label: isActive ? "Rimuovi il filtro su questo canale" : "Filtra tutta la dashboard su questo canale",
          run: () => onFilter({ channel: isActive ? undefined : d.channel ?? undefined }),
        }
      : undefined;
    posts.openPosts({ filter: { channel, sentiment }, action });
  }

  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-lg font-semibold">Mention per canale</CardTitle></CardHeader>
      <CardContent>
        {data.length === 0 ? (
          <EmptyState title="Nessun canale" description="Importa dei dati per vedere la distribuzione per canale." />
        ) : (
        <>
        <ul className="space-y-1.5 text-sm">
          {data.map((d, i) => {
            const t = d.sentiment.pos + d.sentiment.neu + d.sentiment.neg || 1;
            const pct = (n: number) => `${(n / t) * 100}%`;
            const isActive = d.channel != null && d.channel === activeChannel;
            const name = d.channel ?? "(n/d)";
            return (
              <li
                key={i}
                onClick={() => openChannel(d)}
                className={cn(
                  "flex items-center gap-2 rounded px-1 py-0.5 transition-colors duration-150",
                  posts && "cursor-pointer hover:bg-muted/50",
                  isActive && "bg-primary/10"
                )}
              >
                <button type="button" onClick={(e) => { e.stopPropagation(); openChannel(d); }}
                  aria-label={`Vedi i post del canale ${name}`}
                  className="w-28 shrink-0 truncate rounded text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  {name}
                </button>
                <span className="flex h-3 overflow-hidden rounded-full bg-muted" style={{ width: `${(d.volume / max) * 100}%`, minWidth: 8 }}>
                  {SEGMENTS.map((seg) => (
                    <button key={seg.key} type="button" disabled={!posts || d.sentiment[seg.key] === 0}
                      onClick={(e) => { e.stopPropagation(); openChannel(d, seg.key); }}
                      aria-label={`${formatInt(d.sentiment[seg.key])} post ${seg.label} su ${name}`}
                      title={`${formatInt(d.sentiment[seg.key])} ${seg.label}`}
                      className={cn(seg.cls, "h-full p-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                        posts && d.sentiment[seg.key] > 0 && "cursor-pointer hover:opacity-80")}
                      style={{ width: pct(d.sentiment[seg.key]) }} />
                  ))}
                </span>
                <span className="ml-auto shrink-0 text-xs text-muted-foreground">{formatInt(d.volume)}</span>
              </li>
            );
          })}
        </ul>
        {posts && <p className="mt-2 text-[11px] text-muted-foreground">Clicca un canale o un colore della barra per vedere i post.</p>}
        </>
        )}
      </CardContent>
    </Card>
  );
}

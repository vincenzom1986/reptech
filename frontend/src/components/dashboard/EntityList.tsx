import { useState } from "react";
import { EntityItem } from "@/api";
import { EmptyState } from "@/components/ui/empty-state";
import { usePostsDrawer } from "./PostsDrawer";
import { formatInt } from "@/lib/formatNumber";

export function EntityList({ title, items }: { title: string; items: EntityItem[] }) {
  const posts = usePostsDrawer();
  const [expanded, setExpanded] = useState(false);
  const max = Math.max(1, ...items.map((i) => i.volume));
  const shown = expanded ? items : items.slice(0, 8);
  const rest = items.length - 8;
  return (
    <div className="rounded-lg border border-border p-3">
      <div className="mb-2 text-xs font-medium text-muted-foreground">{title}</div>
      <ul className="space-y-1.5 text-sm">
        {items.length === 0 && <li><EmptyState title="Nessuna entità" description="Nessun hashtag o menzione trovato nel periodo selezionato." /></li>}
        {shown.map((it, i) => {
          const t = it.sentiment.pos + it.sentiment.neu + it.sentiment.neg || 1;
          const pct = (n: number) => `${(n / t) * 100}%`;
          return (
            <li key={i} className="flex items-center gap-2">
              {posts ? (
                <button type="button" aria-label={`Vedi i post che contengono ${it.entity}`}
                  onClick={() => posts.openPosts({ filter: { q: it.entity } })}
                  className="w-28 shrink-0 truncate rounded text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  {it.entity}
                </button>
              ) : <span className="w-28 shrink-0 truncate">{it.entity}</span>}
              <span className="flex h-2 overflow-hidden rounded-full bg-muted" style={{ width: `${(it.volume / max) * 100}%`, minWidth: 8 }}>
                <span className="bg-pos" style={{ width: pct(it.sentiment.pos) }} />
                <span className="bg-neu" style={{ width: pct(it.sentiment.neu) }} />
                <span className="bg-neg" style={{ width: pct(it.sentiment.neg) }} />
              </span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{formatInt(it.volume)}</span>
            </li>
          );
        })}
      </ul>
      {rest > 0 && (
        <button onClick={() => setExpanded(!expanded)} className="mt-2 text-xs font-medium text-primary hover:underline">
          {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
        </button>
      )}
    </div>
  );
}

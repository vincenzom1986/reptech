import { useState } from "react";
import { InfluencerRow } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "./InfoHint";
import { EmptyState } from "@/components/ui/empty-state";
import { UNKNOWN_LABEL } from "@/lib/postsQuery";
import { usePostsDrawer } from "./PostsDrawer";
import { formatInt } from "@/lib/formatNumber";

export function TopInfluencers({ data }: { data: InfluencerRow[] }) {
  const posts = usePostsDrawer();
  const [expanded, setExpanded] = useState(false);
  const shown = expanded ? data : data.slice(0, 5);
  const rest = data.length - 5;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="flex items-center gap-1.5 text-lg font-semibold">Influencer <InfoHint text="Classifica per Impatto (0–100): combina follower (60%) e interazioni (40%) normalizzati (log + min-max) per smorzare gli outlier. Autori anonimi/placeholder esclusi." /></CardTitle></CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="py-1.5 pr-2 font-medium">Autore</th>
                <th className="py-1.5 pr-2 font-medium">Impatto</th>
                <th className="py-1.5 pr-2 text-right font-medium">Follower</th>
                <th className="py-1.5 pr-2 text-right font-medium">Post</th>
                <th className="py-1.5 pr-2 text-right font-medium">Interazioni</th>
                <th className="py-1.5 pr-2 text-right font-medium">Eng.rate</th>
                <th className="py-1.5 text-right font-medium">P/N/Neu</th>
              </tr>
            </thead>
            <tbody>
              {data.length === 0 && <tr><td colSpan={7}><EmptyState title="Nessun influencer" description="Nessun autore con dati di follower o interazioni nel periodo selezionato." /></td></tr>}
              {shown.map((row, i) => (
                <tr key={i} className="border-b border-border/60">
                  <td className="py-1.5 pr-2 truncate max-w-[160px]">
                    {posts ? (
                      <button type="button" aria-label={`Vedi i post di ${row.author_handle ?? "autore sconosciuto"}`}
                        onClick={() => posts.openPosts({ filter: { author: row.author_handle ?? UNKNOWN_LABEL, order: "interactions" } })}
                        className="max-w-[160px] truncate rounded text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                        {row.author_handle ?? "(n/d)"}
                      </button>
                    ) : (row.author_handle ?? "(n/d)")}
                  </td>
                  <td className="py-1.5 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="h-2 rounded-full bg-chart" style={{ width: `${row.impact}%`, minWidth: 4 }} />
                      <span className="shrink-0 text-xs">{row.impact.toFixed(1)}</span>
                    </div>
                  </td>
                  <td className="py-1.5 pr-2 text-right">{formatInt(row.followers)}</td>
                  <td className="py-1.5 pr-2 text-right">{row.posts}</td>
                  <td className="py-1.5 pr-2 text-right">{formatInt(row.interactions)}</td>
                  <td className="py-1.5 pr-2 text-right">
                    {row.engagement_rate == null ? "—" : (row.engagement_rate * 100).toFixed(1) + "%"}
                  </td>
                  <td className="py-1.5 text-right">
                    <span className="text-pos">{row.pos}</span> / <span className="text-neg">{row.neg}</span> / <span className="text-muted-foreground">{row.neu}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {rest > 0 && (
          <button type="button" onClick={() => setExpanded((v) => !v)}
            className="mt-2 text-xs font-medium text-primary hover:underline">
            {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
          </button>
        )}
      </CardContent>
    </Card>
  );
}

import { EnrichedAuthorRow } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { UNKNOWN_LABEL } from "@/lib/postsQuery";
import { usePostsDrawer } from "./PostsDrawer";
import { formatInt } from "@/lib/formatNumber";

export function TopAuthorsTable({ rows }: { rows: EnrichedAuthorRow[] }) {
  const posts = usePostsDrawer();
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-base font-medium">Top autori</CardTitle></CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="py-1.5 pr-2 font-medium">Autore</th>
                <th className="py-1.5 pr-2 font-medium">Canale</th>
                <th className="py-1.5 pr-2 text-right font-medium">Menzioni</th>
                <th className="py-1.5 pr-2 text-right font-medium">P/N/Neu</th>
                <th className="py-1.5 pr-2 text-right font-medium">Reach medio</th>
                <th className="py-1.5 text-right font-medium">Interaz. medie</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={6} className="py-3 text-muted-foreground">nessun dato</td></tr>}
              {rows.map((a, i) => (
                <tr key={i} className="border-b border-border/60">
                  <td className="py-1.5 pr-2 truncate max-w-[160px]">
                    {posts ? (
                      <button type="button" aria-label={`Vedi i post di ${a.author_handle ?? "autore sconosciuto"}`}
                        onClick={() => posts.openPosts({ filter: { author: a.author_handle ?? UNKNOWN_LABEL, order: "interactions" } })}
                        className="max-w-[160px] truncate rounded text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                        {a.author_handle ?? "(n/d)"}
                      </button>
                    ) : (a.author_handle ?? "(n/d)")}
                  </td>
                  <td className="py-1.5 pr-2 text-muted-foreground">{a.channel ?? "(n/d)"}</td>
                  <td className="py-1.5 pr-2 text-right">{a.mentions}</td>
                  <td className="py-1.5 pr-2 text-right">
                    <span className="text-pos">{a.pos}</span> / <span className="text-neg">{a.neg}</span> / <span className="text-muted-foreground">{a.neu}</span>
                  </td>
                  <td className="py-1.5 pr-2 text-right">{formatInt(a.reach_avg)}</td>
                  <td className="py-1.5 text-right">{a.interactions_avg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

import { InfluencerRow } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function TopInfluencers({ data }: { data: InfluencerRow[] }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Influencer</CardTitle></CardHeader>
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
              {data.length === 0 && <tr><td colSpan={7} className="py-3 text-muted-foreground">nessun dato</td></tr>}
              {data.map((row, i) => (
                <tr key={i} className="border-b border-border/60">
                  <td className="py-1.5 pr-2 truncate max-w-[160px]">{row.author_handle ?? "(n/d)"}</td>
                  <td className="py-1.5 pr-2">
                    <div className="flex items-center gap-1.5">
                      <span className="h-2 rounded-full bg-chart" style={{ width: `${row.impact}%`, minWidth: 4 }} />
                      <span className="shrink-0 text-xs">{row.impact.toFixed(1)}</span>
                    </div>
                  </td>
                  <td className="py-1.5 pr-2 text-right">{row.followers.toLocaleString("it-IT")}</td>
                  <td className="py-1.5 pr-2 text-right">{row.posts}</td>
                  <td className="py-1.5 pr-2 text-right">{row.interactions.toLocaleString("it-IT")}</td>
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
      </CardContent>
    </Card>
  );
}

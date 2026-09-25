import { X } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ReptechFilters, ReptechTopicDetail, getReptechTopicDetail } from "@/api";
import { Button } from "@/components/ui/button";
import { formatPct, formatScore, periodLabel } from "@/lib/reptechFormat";
import { n, Panel, SentimentBar, SentimentLegend } from "./widgets";
import { useReptech } from "./useReptech";
import { ChartA11y } from "./ChartA11y";

const AXIS = { fontSize: 11, tickLine: false, axisLine: false, stroke: "hsl(var(--muted-foreground))" } as const;

/** Approfondimento su un ambito di tutela (RF-WEB-DASH-HOME-OBB-005): concentrazione degli enti,
 *  post e articoli nel tempo, parole chiave. */
export function TopicDetail({ projectId, topic, filters, onClose, onPickEntity }: {
  projectId: number; topic: string; filters: ReptechFilters; onClose: () => void; onPickEntity?: (k: string) => void;
}) {
  const { data: d, error } = useReptech<ReptechTopicDetail>(() => getReptechTopicDetail(projectId, topic, filters), [projectId, topic, filters]);
  return (
    <Panel title={`Approfondimento · ${d?.name ?? topic}`} className="border-primary/40"
      hint="Ambito del Dizionario Tematico: enti più coinvolti, andamento di post e articoli, parole chiave che hanno determinato la classificazione."
      action={<Button size="sm" variant="ghost" className="h-7" onClick={onClose} aria-label="Chiudi approfondimento"><X className="h-4 w-4" /></Button>}>
      {error && <p className="text-sm text-destructive">Errore: {error}</p>}
      {!d ? <p className="text-sm text-muted-foreground">Caricamento…</p> : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
            <span><b className="tabular-nums">{n(d.totals.posts)}</b> post</span>
            <span><b className="tabular-nums">{n(d.totals.interlocutions)}</b> interlocuzioni</span>
            <span><b className="tabular-nums">{n(d.totals.articles)}</b> articoli</span>
            <span>score medio <b className="tabular-nums">{formatScore(d.totals.avg_score)}</b></span>
          </div>
          <div className="space-y-1"><SentimentBar split={d.sentiment} /><SentimentLegend /></div>
          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <h4 className="mb-2 text-xs font-medium text-muted-foreground">Enti sul topic (quota del volume del topic)</h4>
              {d.entities.length === 0 ? <p className="text-sm text-muted-foreground">nessun ente</p> : (
                <ul className="space-y-1.5 text-sm">
                  {d.entities.slice(0, 10).map((e) => (
                    <li key={e.entity}>
                      <button type="button" className="flex w-full items-center gap-2 text-left hover:text-primary" onClick={() => onPickEntity?.(e.entity)}
                        title={`${e.name}: ${e.posts} post, ${e.articles} articoli, negativi ${formatPct(e.negative_pct)}, score medio ${formatScore(e.avg_score)}`}>
                        <span className="w-40 shrink-0 truncate">{e.name}</span>
                        <span className="h-2 rounded-full bg-chart" style={{ width: `${e.share_pct ?? 0}%`, minWidth: 4 }} />
                        <span className="ml-auto shrink-0 text-xs tabular-nums text-muted-foreground">{formatPct(e.share_pct)} · neg. {formatPct(e.negative_pct)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h4 className="mb-2 text-xs font-medium text-muted-foreground">Post e articoli nel tempo</h4>
              {d.monthly.length === 0 ? <p className="text-sm text-muted-foreground">nessun dato</p> : (
                <ChartA11y label="Post e articoli al mese sul topic" data={d.monthly.map((m) => ({ ...m, label: periodLabel(m.month) }))} x="label" xName="Mese" series={[{ key: "posts", name: "Post" }, { key: "articles", name: "Articoli" }]}><ResponsiveContainer width="100%" height={200}>
                  <BarChart data={d.monthly.map((m) => ({ ...m, label: periodLabel(m.month) }))} margin={{ left: -20, right: 8, top: 4 }}>
                    <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
                    <XAxis dataKey="label" {...AXIS} />
                    <YAxis allowDecimals={false} {...AXIS} />
                    <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="posts" name="Post" fill="hsl(var(--chart))" />
                    <Bar dataKey="articles" name="Articoli" fill="hsl(var(--muted-foreground) / 0.6)" />
                  </BarChart>
                </ResponsiveContainer></ChartA11y>
              )}
            </div>
          </div>
          {d.keywords.length > 0 && (
            <div>
              <h4 className="mb-2 text-xs font-medium text-muted-foreground">Parole chiave</h4>
              <div className="flex flex-wrap gap-1.5">
                {d.keywords.map((k) => <span key={k.keyword} className="rounded-full border px-2.5 py-0.5 text-xs">{k.keyword} <span className="text-muted-foreground">{n(k.count)}</span></span>)}
              </div>
            </div>
          )}
        </div>
      )}
    </Panel>
  );
}

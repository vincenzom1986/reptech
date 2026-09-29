import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ReptechComparison as CompData, ReptechFilters, SourceCount, getReptechComparison } from "@/api";
import { formatPct, formatScore, periodLabel, SENTIMENT_SHORT } from "@/lib/reptechFormat";
import { Kpi, n, Panel } from "./widgets";
import { useReptech } from "./useReptech";
import { ChartA11y } from "./ChartA11y";

const AXIS = { fontSize: 11, tickLine: false, axisLine: false, stroke: "hsl(var(--muted-foreground))" } as const;
const POSTS = "hsl(var(--chart))";
const ARTICLES = "hsl(var(--muted-foreground) / 0.6)";

function sources(list: SourceCount[]): string {
  return list.map((s) => `${s.source} ${s.count.toLocaleString("it-IT")}`).join(" · ") || "—";
}

/** Tooltip per classe di sentiment: volumi di post e articoli con il dettaglio per fonte. */
function SentimentTip({ active, payload }: { active?: boolean; payload?: { payload: CompData["sentiment"][number] & { label: string } }[] }) {
  if (!active || !payload?.length) return null;
  const x = payload[0].payload;
  return (
    <div className="max-w-xs rounded-lg border bg-popover p-2 text-xs shadow">
      <div className="mb-1 font-medium">{x.label}</div>
      <div><b>Post</b> {n(x.posts)} ({formatPct(x.posts_pct)}) — {sources(x.posts_by_source)}</div>
      <div className="mt-0.5"><b>Articoli</b> {n(x.articles)} ({formatPct(x.articles_pct)}) — {sources(x.articles_by_source)}</div>
    </div>
  );
}

/** Sezione comparativa social vs news (RF-WEB-DASH-COMP-OBB-001). */
export function ReptechComparison({ projectId, filters }: { projectId: number; filters: ReptechFilters }) {
  const { data: d, error } = useReptech<CompData>(() => getReptechComparison(projectId, filters), [projectId, filters]);
  if (error) return <p className="text-sm text-destructive">Errore: {error}</p>;
  if (!d) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  const monthly = d.monthly.map((m) => ({ ...m, label: periodLabel(m.month) }));
  const sentiment = d.sentiment.map((s) => ({ ...s, label: SENTIMENT_SHORT[s.class] }));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Post degli utenti" value={n(d.totals.posts)} />
        <Kpi label="Articoli di stampa" value={n(d.totals.articles)} />
        <Kpi label="Score medio post" value={formatScore(d.totals.posts_score)} />
        <Kpi label="Score medio articoli" value={formatScore(d.totals.articles_score)} />
      </div>
      <Panel title="Post e articoli nel tempo" hint="Numero totale di post degli utenti e di articoli di stampa per mese.">
        {monthly.length === 0 ? <p className="text-sm text-muted-foreground">nessun dato nel periodo</p> : (
          <ChartA11y label="Post e articoli per mese" data={monthly} x="label" xName="Mese" series={[{ key: "posts", name: "Post" }, { key: "articles", name: "Articoli" }]}><ResponsiveContainer width="100%" height={260}>
            <LineChart data={monthly} margin={{ left: -10, right: -10, top: 4 }}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="label" {...AXIS} />
              {/* due assi: i volumi di post e articoli differiscono di ordini di grandezza */}
              <YAxis yAxisId="p" allowDecimals={false} {...AXIS} />
              <YAxis yAxisId="a" orientation="right" allowDecimals={false} {...AXIS} />
              <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line yAxisId="p" type="monotone" dataKey="posts" name="Post (asse sinistro)" stroke={POSTS} strokeWidth={2.5} dot />
              <Line yAxisId="a" type="monotone" dataKey="articles" name="Articoli (asse destro)" stroke={ARTICLES} strokeWidth={2.5} dot />
            </LineChart>
          </ResponsiveContainer></ChartA11y>
        )}
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Post e articoli per sentiment" hint="Per classe di sentiment: volumi di post e di articoli; nel tooltip il dettaglio per fonte (canale social o testata).">
          <ChartA11y label="Post e articoli per classe di sentiment" data={sentiment} x="label" xName="Classe" series={[{ key: "posts", name: "Post" }, { key: "articles", name: "Articoli" }]}><ResponsiveContainer width="100%" height={240}>
            <BarChart data={sentiment} margin={{ left: -10, right: 8, top: 4 }}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="label" {...AXIS} />
              <YAxis allowDecimals={false} {...AXIS} />
              <Tooltip content={<SentimentTip />} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="posts" name="Post" fill={POSTS} radius={[4, 4, 0, 0]} />
              <Bar dataKey="articles" name="Articoli" fill={ARTICLES} radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer></ChartA11y>
        </Panel>
        <Panel title="Score medio nel tempo" hint="Media mensile degli score di sentiment (da -1 a +1) di post e articoli.">
          {monthly.length === 0 ? <p className="text-sm text-muted-foreground">nessun dato nel periodo</p> : (
            <ChartA11y label="Score medio per mese" data={monthly} x="label" xName="Mese" series={[{ key: "posts_score", name: "Post" }, { key: "articles_score", name: "Articoli" }]}><ResponsiveContainer width="100%" height={240}>
              <LineChart data={monthly} margin={{ left: -10, right: 8, top: 4 }}>
                <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis domain={[-1, 1]} {...AXIS} />
                <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 }}
                  formatter={(v: number, name: string) => [formatScore(v), name]} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="posts_score" name="Post" stroke={POSTS} strokeWidth={2.5} dot connectNulls />
                <Line type="monotone" dataKey="articles_score" name="Articoli" stroke={ARTICLES} strokeWidth={2.5} dot connectNulls />
              </LineChart>
            </ResponsiveContainer></ChartA11y>
          )}
        </Panel>
      </div>
      <Panel title="Volumi per fonte e sentiment">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted-foreground">
              <tr><th className="py-1 pr-3 font-medium">Sentiment</th><th className="py-1 pr-3 font-medium">Post (per canale)</th><th className="py-1 font-medium">Articoli (per testata)</th></tr>
            </thead>
            <tbody className="divide-y">
              {sentiment.map((s) => (
                <tr key={s.class} className="align-top">
                  <td className="py-1.5 pr-3">{s.label}</td>
                  <td className="py-1.5 pr-3"><b className="tabular-nums">{n(s.posts)}</b> <span className="text-xs text-muted-foreground">{sources(s.posts_by_source)}</span></td>
                  <td className="py-1.5"><b className="tabular-nums">{n(s.articles)}</b> <span className="text-xs text-muted-foreground">{sources(s.articles_by_source)}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}

import { useState } from "react";
import { AlertTriangle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ReptechFilters, ReptechNews as NewsData, SENTIMENT_CLASSES, getReptechNews } from "@/api";
import { anomalyText, formatPct, formatScore, periodLabel, SENTIMENT_COLORS, SENTIMENT_SHORT, topicLabel, topicSeriesLabel } from "@/lib/reptechFormat";
import { GeneralTopics } from "./GeneralTopics";
import { MentionReader } from "./MentionReader";
import { Kpi, n, Panel, SentimentBar, SentimentLegend } from "./widgets";
import { useReptech } from "./useReptech";
import { ChartA11y } from "./ChartA11y";

const AXIS = { fontSize: 11, tickLine: false, axisLine: false, stroke: "hsl(var(--muted-foreground))" } as const;
const TIP = { contentStyle: { borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 } };
const SERIES_COLORS = ["hsl(var(--chart))", "hsl(var(--chart) / 0.75)", "hsl(var(--chart) / 0.55)", "hsl(var(--chart) / 0.4)",
  "hsl(var(--chart) / 0.28)", "hsl(var(--muted-foreground) / 0.45)", "hsl(var(--muted-foreground) / 0.2)"];
const ARTICLES = [{ id: "articles" as const, label: "Articoli" }];

/** Sezione "news database" (RF-WEB-DASH-NEWS-OBB-001…005, RF-NEWS-OBB-006, RF-NEWS-QUAN-002). */
export function ReptechNews({ projectId, filters }: { projectId: number; filters: ReptechFilters }) {
  const { data: d, error } = useReptech<NewsData>(() => getReptechNews(projectId, filters), [projectId, filters]);
  const [ambito, setAmbito] = useState<string | null>(null);
  const [keyword, setKeyword] = useState<string | undefined>();
  const [general, setGeneral] = useState<number | undefined>();
  if (error) return <p className="text-sm text-destructive">Errore: {error}</p>;
  if (!d) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  const t = d.totals;
  const sel = d.ambiti.find((a) => a.topic === ambito) ?? d.ambiti.find((a) => a.topic !== "__none__");
  const readerFilters = ambito ? { ...filters, topics: [ambito] } : filters;
  const query = { keyword, general_topic: general };
  const monthly = d.monthly_sentiment.map((r) => ({ ...r, label: periodLabel(r.month) }));
  const monthlyTopics = d.monthly_topics.rows.map((r) => ({ ...r, label: periodLabel(r.month) }));
  const series = d.monthly_topics.series.filter((s) => d.monthly_topics.rows.some((r) => Number(r[s]) > 0));
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Articoli di stampa" value={n(t.articles)} hint="Articoli che menzionano gli enti vigilati. Esclusi: articoli senza corpo o senza titolo, titoli troppo corti, articoli con il solo titolo (per esempio da GDELT), rubriche di mercato (dal titolo) e rassegne, articoli con più di 4 enti senza ambiti di tutela, duplicati." />
        <Kpi label="Su tematiche di tutela" value={n(t.tutela)} sub={`${formatPct(t.tutela_pct)} degli articoli`}
          hint="Articoli classificati in almeno un ambito del Dizionario Tematico." />
        <Kpi label="Score medio (tematiche di tutela)" value={formatScore(t.avg_score_tutela)} sub={`tutti gli articoli ${formatScore(t.avg_score)}`}
          hint="Score da -1 (fortemente negativo) a +1 (fortemente positivo), una cifra decimale per articolo." />
        <Kpi label="Anomalie nel periodo" value={n(d.anomalies.length)} hint="Crescite repentine di articoli su tematiche di tutela o virate del sentiment verso il negativo, per ente." />
      </div>

      {d.anomalies.length > 0 && (
        <Panel title="Anomalie sugli articoli" hint="Crescita: articoli su tematiche di tutela nel mese oltre 2 deviazioni standard sopra la media dei mesi precedenti (almeno 3 articoli). Sentiment: score medio del mese nell'area negativa e calato di almeno 0,4 rispetto ai mesi precedenti.">
          <ul className="space-y-1.5 text-sm">
            {d.anomalies.map((a) => (
              <li key={`${a.kind}-${a.entity}-${a.month}`} className="flex items-start gap-2">
                <AlertTriangle className={`mt-0.5 h-4 w-4 shrink-0 ${a.kind === "sentiment" ? "text-neg" : "text-amber-500"}`} />
                <span>{anomalyText(a)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Articoli per sentiment" hint="Numero e quota di articoli per classe di sentiment.">
          <ul className="space-y-1.5 text-sm">
            {d.sentiment.map((s) => (
              <li key={s.class} className="flex items-center gap-2" title={`${SENTIMENT_SHORT[s.class]}: ${s.count} articoli (${formatPct(s.pct)})`}>
                <span className="w-24 shrink-0">{SENTIMENT_SHORT[s.class]}</span>
                <span className="h-2 rounded-full" style={{ width: `${s.pct ?? 0}%`, minWidth: 4, background: SENTIMENT_COLORS[s.class] }} />
                <span className="ml-auto shrink-0 text-xs tabular-nums text-muted-foreground">{n(s.count)} · {formatPct(s.pct)}</span>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title="Articoli nel tempo per sentiment" hint="Numero di articoli al mese, per classe di sentiment.">
          {monthly.length === 0 ? <p className="text-sm text-muted-foreground">nessun articolo nel periodo</p> : (
            <ChartA11y label="Articoli al mese per classe di sentiment" data={monthly} x="label" xName="Mese" series={SENTIMENT_CLASSES.map((c) => ({ key: c, name: SENTIMENT_SHORT[c] }))}><ResponsiveContainer width="100%" height={220}>
              <BarChart data={monthly} margin={{ left: -20, right: 8, top: 4 }}>
                <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis allowDecimals={false} {...AXIS} />
                <Tooltip {...TIP} />
                {SENTIMENT_CLASSES.map((c, i) => (
                  <Bar key={c} dataKey={c} name={SENTIMENT_SHORT[c]} stackId="s" fill={SENTIMENT_COLORS[c]}
                    radius={i === SENTIMENT_CLASSES.length - 1 ? [4, 4, 0, 0] : undefined} />
                ))}
              </BarChart>
            </ResponsiveContainer></ChartA11y>
          )}
          <SentimentLegend />
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Ambiti di tutela" hint="Topic del Dizionario Tematico, dal più trattato. Clic per vedere le parole chiave che hanno determinato la classificazione e gli articoli.">
          <ul className="space-y-2 text-sm">
            {d.ambiti.map((a) => (
              <li key={a.topic}>
                <button type="button" disabled={a.topic === "__none__"}
                  className={`w-full rounded-md p-1 text-left hover:bg-muted/50 ${sel?.topic === a.topic ? "bg-muted" : ""}`}
                  onClick={() => { setAmbito(a.topic); setKeyword(undefined); setGeneral(undefined); }}
                  title={`${topicLabel(a.topic)}: ${a.count} articoli, score medio ${formatScore(a.avg_score)}`}>
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="truncate">{topicLabel(a.topic)}</span>
                    <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{n(a.count)} · {formatPct(a.pct)}</span>
                  </div>
                  <SentimentBar split={a.sentiment} />
                </button>
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title={sel ? `Parole chiave · ${topicLabel(sel.topic)}` : "Parole chiave"}
          hint="Parole del Dizionario Tematico trovate negli articoli dell'ambito. Clic per leggere gli articoli che contengono la parola, dal più negativo.">
          {!sel || sel.keywords.length === 0 ? <p className="text-sm text-muted-foreground">nessuna parola chiave nel periodo</p> : (
            <div className="flex flex-wrap gap-1.5">
              {sel.keywords.map((k) => (
                <button key={k.keyword} type="button"
                  onClick={() => { setAmbito(sel.topic); setKeyword(k.keyword === keyword ? undefined : k.keyword); setGeneral(undefined); }}
                  className={`rounded-full border px-2.5 py-0.5 text-xs hover:border-primary ${keyword === k.keyword ? "border-primary bg-primary/10 text-primary" : ""}`}>
                  {k.keyword} <span className="tabular-nums text-muted-foreground">{n(k.count)}</span>
                </button>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel title="Ambiti di tutela nel tempo" hint="Articoli al mese per i principali ambiti di tutela.">
        {monthlyTopics.length === 0 ? <p className="text-sm text-muted-foreground">nessun articolo nel periodo</p> : (
          <ChartA11y label="Articoli al mese per ambito di tutela" data={monthlyTopics} x="label" xName="Mese" series={series.map((s) => ({ key: s, name: topicSeriesLabel(s) }))}><ResponsiveContainer width="100%" height={240}>
            <BarChart data={monthlyTopics} margin={{ left: -20, right: 8, top: 4 }}>
              <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="label" {...AXIS} />
              <YAxis allowDecimals={false} {...AXIS} />
              <Tooltip {...TIP} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {series.map((s, i) => (
                <Bar key={s} dataKey={s} name={topicSeriesLabel(s)} stackId="t" fill={SERIES_COLORS[i % SERIES_COLORS.length]} />
              ))}
            </BarChart>
          </ResponsiveContainer></ChartA11y>
        )}
      </Panel>

      <Panel title="Topic generali negli articoli" hint="Argomenti individuati senza regole prestabilite (topic modelling non supervisionato, BERTopic) sul testo degli articoli con il nome dell'ente mascherato. Clic per leggere gli articoli del topic.">
        <GeneralTopics projectId={projectId} items={d.general} selected={general}
          onPick={(g) => { setGeneral(g === general ? undefined : g); setKeyword(undefined); setAmbito(null); }} />
      </Panel>

      <MentionReader key={JSON.stringify([readerFilters, query])} projectId={projectId} filters={readerFilters}
        kinds={ARTICLES} initialKind="articles" initialOrder="sentiment" query={query}
        title={ambito ? `Articoli · ${topicLabel(ambito)}` : "Articoli"}
        onClear={() => { setKeyword(undefined); setGeneral(undefined); }} />
    </div>
  );
}

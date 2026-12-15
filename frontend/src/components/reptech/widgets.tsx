import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { MonthlyKind, Popularity, RankedEntity, SentimentSplit, TopicRow } from "@/api";
import { SENTIMENT_CLASSES } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { InfoHint } from "@/components/dashboard/InfoHint";
import { formatPct, formatScore, periodLabel, SENTIMENT_COLORS, SENTIMENT_SHORT, topicLabel } from "@/lib/reptechFormat";
import { ChartA11y } from "./ChartA11y";

const AXIS = { fontSize: 11, tickLine: false, axisLine: false, stroke: "hsl(var(--muted-foreground))" } as const;
const TIP = { contentStyle: { borderRadius: 8, border: "1px solid hsl(var(--border))", fontSize: 12 } };

export function Panel({ title, hint, children, className, action }: {
  title: string; hint?: string; children: React.ReactNode; className?: string; action?: React.ReactNode;
}) {
  return (
    <Card className={className}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-1.5 text-sm font-medium">{title}{hint && <InfoHint text={hint} />}
          {action && <span className="ml-auto">{action}</span>}</CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function Kpi({ label, value, sub, hint }: { label: string; value: string; sub?: string; hint?: string }) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center gap-1 text-xs text-muted-foreground">{label}{hint && <InfoHint text={hint} />}</div>
        <div className="mt-1 text-2xl font-semibold tabular-nums">{value}</div>
        {sub && <div className="mt-0.5 text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  );
}

export const n = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v.toLocaleString("it-IT"));

/** Barra impilata delle 5 classi di sentiment, con valori al passaggio del mouse. */
export function SentimentBar({ split }: { split: SentimentSplit }) {
  const total = SENTIMENT_CLASSES.reduce((a, c) => a + (split[c] ?? 0), 0);
  if (!total) return <div className="h-2 rounded-full bg-muted" />;
  return (
    <div className="flex h-2 w-full overflow-hidden rounded-full" role="img"
      aria-label={SENTIMENT_CLASSES.map((c) => `${SENTIMENT_SHORT[c]} ${split[c] ?? 0}`).join(", ")}>
      {SENTIMENT_CLASSES.map((c) => (split[c] ?? 0) > 0 && (
        <div key={c} title={`${SENTIMENT_SHORT[c]}: ${split[c]} (${formatPct(Math.round((1000 * split[c]) / total) / 10)})`}
          style={{ width: `${(100 * split[c]) / total}%`, background: SENTIMENT_COLORS[c] }} />
      ))}
    </div>
  );
}

export function SentimentLegend() {
  return (
    <div className="flex flex-wrap gap-3 text-[11px] text-muted-foreground">
      {SENTIMENT_CLASSES.map((c) => (
        <span key={c} className="flex items-center gap-1"><span className="h-2 w-2 rounded-full" style={{ background: SENTIMENT_COLORS[c] }} />{SENTIMENT_SHORT[c]}</span>
      ))}
    </div>
  );
}

export function SentimentDistribution({ split }: { split: SentimentSplit }) {
  const data = SENTIMENT_CLASSES.map((c) => ({ name: SENTIMENT_SHORT[c], value: split[c] ?? 0, fill: SENTIMENT_COLORS[c] }));
  return (
    <ChartA11y label="Distribuzione per classe di sentiment" data={data} x="name" xName="Classe" series={[{ key: "value", name: "Contenuti" }]}><ResponsiveContainer width="100%" height={180}>
      <BarChart data={data} margin={{ left: -20, right: 8, top: 4 }}>
        <XAxis dataKey="name" {...AXIS} />
        <YAxis allowDecimals={false} {...AXIS} />
        <Tooltip {...TIP} />
        <Bar dataKey="value" name="Contenuti" radius={[4, 4, 0, 0]}>
          {data.map((d) => <Cell key={d.name} fill={d.fill} />)}
        </Bar>
      </BarChart>
    </ResponsiveContainer></ChartA11y>
  );
}

/** Andamento mensile esplicite/implicite (barre impilate). */
export function MonthlyKindChart({ data }: { data: MonthlyKind[] }) {
  if (!data.length) return <p className="text-sm text-muted-foreground">nessun dato nel periodo</p>;
  const rows = data.map((d) => ({ ...d, label: periodLabel(d.month) }));
  return (
    <ChartA11y label="Andamento mensile per tipo di menzione" data={rows} x="label" xName="Mese" series={[{ key: "explicit", name: "Esplicite" }, { key: "implicit", name: "Implicite" }, { key: "total", name: "Totale" }]}><ResponsiveContainer width="100%" height={220}>
      <BarChart data={rows} margin={{ left: -20, right: 8, top: 4 }}>
        <CartesianGrid vertical={false} stroke="hsl(var(--border))" />
        <XAxis dataKey="label" {...AXIS} />
        <YAxis allowDecimals={false} {...AXIS} />
        <Tooltip {...TIP} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        <Bar dataKey="explicit" name="Esplicite" stackId="k" fill="hsl(var(--chart))" />
        <Bar dataKey="implicit" name="Implicite" stackId="k" fill="hsl(var(--chart) / 0.4)" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer></ChartA11y>
  );
}

export function MonthlyLine({ data, dataKey, name }: { data: { month: string }[]; dataKey: string; name: string }) {
  if (!data.length) return <p className="text-sm text-muted-foreground">nessun dato nel periodo</p>;
  const rows = data.map((d) => ({ ...d, label: periodLabel(d.month) }));
  return (
    <ChartA11y label={`${name} per mese`} data={rows} x="label" xName="Mese" series={[{ key: dataKey, name }]}><ResponsiveContainer width="100%" height={160}>
      <LineChart data={rows} margin={{ left: -20, right: 8, top: 4 }}>
        <XAxis dataKey="label" {...AXIS} />
        <YAxis {...AXIS} />
        <Tooltip {...TIP} />
        <Line type="monotone" dataKey={dataKey} name={name} stroke="hsl(var(--chart))" strokeWidth={2.5} dot />
      </LineChart>
    </ResponsiveContainer></ChartA11y>
  );
}

/** Classifica di enti cliccabile: il click imposta il filtro ente. */
export function EntityRank({ items, metric, onPick }: {
  items: RankedEntity[]; metric: "count" | "negative_pct"; onPick?: (key: string) => void;
}) {
  if (!items.length) return <p className="text-sm text-muted-foreground">nessun ente con dati sufficienti</p>;
  const max = Math.max(1, ...items.map((i) => (metric === "count" ? i.count : i.negative_pct ?? 0)));
  return (
    <ul className="space-y-1.5 text-sm">
      {items.map((it) => {
        const v = metric === "count" ? it.count : it.negative_pct ?? 0;
        return (
          <li key={it.entity}>
            <button type="button" onClick={() => onPick?.(it.entity)} className="flex w-full items-center gap-2 text-left hover:text-primary"
              title={`${it.name}: ${it.count} contenuti, ${it.negative} negativi (${formatPct(it.negative_pct)})`}>
              <span className="w-40 shrink-0 truncate">{it.name}</span>
              <span className={`h-2 rounded-full ${metric === "count" ? "bg-chart" : "bg-neg"}`} style={{ width: `${(v / max) * 100}%`, minWidth: 4 }} />
              <span className="ml-auto shrink-0 text-xs tabular-nums text-muted-foreground">{metric === "count" ? n(v) : formatPct(v)}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** Topic con volume e composizione di sentiment; il click imposta il filtro topic. */
export function TopicTable({ items, onPick }: { items: TopicRow[]; onPick?: (topic: string) => void }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">nessun topic nel periodo</p>;
  return (
    <div className="space-y-2">
      <ul className="space-y-2 text-sm">
        {items.map((t) => (
          <li key={t.topic}>
            <button type="button" className="w-full text-left hover:text-primary" disabled={t.topic === "__none__"}
              onClick={() => onPick?.(t.topic)} title={`${topicLabel(t.topic)}: ${t.count} contenuti, score medio ${formatScore(t.avg_score)}`}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="truncate">{topicLabel(t.topic)}</span>
                <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{n(t.count)} · score {formatScore(t.avg_score)}</span>
              </div>
              <SentimentBar split={t.sentiment} />
            </button>
          </li>
        ))}
      </ul>
      <SentimentLegend />
    </div>
  );
}

export function PopularityBlock({ label, p }: { label: string; p: Popularity }) {
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-xs text-muted-foreground">totale {n(p.total)} · media {p.avg === null ? "—" : p.avg.toLocaleString("it-IT")} {p.available === undefined ? "per contenuto" : `sui ${n(p.available)} contenuti con dato disponibile`}</span>
      </div>
      <MonthlyLine data={p.monthly_avg} dataKey="avg" name={`${label} medi`} />
    </div>
  );
}

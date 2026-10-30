import { formatDay, formatDayMonth, formatDayShort } from "@/lib/dateIt";
import { formatInt } from "@/lib/formatNumber";
import { LBL } from "@/lib/lens/core";
import { niceScale } from "@/lib/lens/scale";
import { dailySeries, topDays } from "@/lib/lens/series";
import type { Days, LensFilters } from "@/lib/lens/filters";
import type { LensRow, Sentiment } from "@/lib/lens/types";
import { CLICK_CLS, mouseClickProps } from "./clickable";
import { SENT_COLOR } from "./colors";
import { SentimentLegend } from "./SentimentLegend";
import { ROVING_HINT, useRoving } from "./roving";

const W = 700, H = 200, P = 30;

/** Usage: <LineChart rows={rows} filters={ctx.filters} days={ctx.payload.days} series={["negative"]} title="Trend negativo" drill={ctx.drill} />
 *  Daily lines per sentiment over [filters.from, filters.to]; each day with data is clickable (mouse; the "Picchi" links
 *  and the sr-only table are the keyboard path). SVG scales with the container width. */
export function LineChart({ rows, filters, days, series, title, drill }: {
  rows: LensRow[]; filters: LensFilters; days: Days; series: Sentiment[]; title: string;
  drill: (title: string, rows: LensRow[]) => void;
}) {
  const daily = dailySeries(rows, filters, days, series);
  const peaks = topDays(rows, series, 3);
  // each section has its own scale, with round ticks (max of the plotted days)
  const { max, ticks } = niceScale(Math.max(0, ...daily.flatMap((d) => series.map((x) => d.counts[x]))));
  const n = daily.length;
  const x = (i: number) => P + (i * (W - 2 * P)) / Math.max(1, n - 1);
  const y = (v: number) => H - P - (v * (H - 2 * P)) / max;
  const wd = (W - 2 * P) / Math.max(1, n - 1);
  const step = Math.ceil(n / 10) || 1;
  const open = (d: string, rs: LensRow[]) => drill(`${title} · ${formatDay(d)}`, rs);
  const label = `${title}: andamento giornaliero di ${series.map((s) => LBL[s]).join(", ")}`;
  // the days with mentions get a button; the arrows move between them (one Tab stop for the whole table)
  const withRows = daily.filter((d) => d.rows.length > 0).map((d) => d.d);
  const roving = useRoving(withRows.length);
  return (
    <div>
      <SentimentLegend only={series} />
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={label}>
        <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="hsl(var(--border))" />
        {ticks.map((v) => {
          return (
            <g key={v}>
              <line x1={P} y1={y(v)} x2={W - P} y2={y(v)} stroke="hsl(var(--border))" strokeDasharray="3 4" />
              <text x={2} y={y(v) + 3} style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>{v}</text>
            </g>
          );
        })}
        {series.map((s) => {
          const pts = daily.map((d, i) => `${x(i)},${y(d.counts[s])}`);
          return n ? (
            <g key={s}>
              <polygon fill={SENT_COLOR[s]} fillOpacity={0.05} points={`${x(0)},${H - P} ${pts.join(" ")} ${x(n - 1)},${H - P}`} />
              <polyline fill="none" stroke={SENT_COLOR[s]} strokeWidth={1.8} strokeLinejoin="round" strokeLinecap="round" points={pts.join(" ")} />
            </g>
          ) : null;
        })}
        {daily.map((d, i) => i % step === 0 && (
          <text key={`l${d.d}`} x={x(i) - 12} y={H - P + 14} style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>{formatDayMonth(d.d)}</text>
        ))}
        {daily.map((d, i) => d.rows.length > 0 && (
          <rect key={`h${d.d}`} {...mouseClickProps(`${formatDayShort(d.d)}: ${formatInt(d.rows.length)} mention`, () => open(d.d, d.rows))}
            className={`${CLICK_CLS} fill-transparent hover:fill-primary/10`} x={x(i) - wd / 2} y={P - 10} width={wd} height={H - 2 * P + 10}>
            <title>{`${formatDayShort(d.d)}: ${d.rows.length} mention · clicca per leggerle`}</title>
          </rect>
        ))}
      </svg>
      <p className="mt-2 text-xs text-muted-foreground">
        Picchi:{" "}
        {peaks.map(([d, rs], i) => (
          <span key={d}>
            {i > 0 && ", "}
            <button type="button" className="font-semibold text-[hsl(var(--primary-2))] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" onClick={() => open(d, rs)}>{formatDayShort(d)} ({formatInt(rs.length)})</button>
          </span>
        ))}
        {peaks.length === 0 && "nessuno"} · clicca un giorno del grafico per leggere le mention · scala di questa sezione (0–{formatInt(max)})
      </p>
      <table className="sr-only focus-within:not-sr-only focus-within:mt-2 focus-within:text-xs">
        <caption>{label}<span className="sr-only">. {ROVING_HINT}</span></caption>
        <thead><tr><th>Giorno</th>{series.map((s) => <th key={s}>{LBL[s]}</th>)}</tr></thead>
        <tbody>{daily.map((d) => <tr key={d.d}><td>{d.rows.length > 0
          ? <button type="button" {...roving.props(withRows.indexOf(d.d))} className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" aria-label={`${formatDay(d.d)}: ${formatInt(d.rows.length)} mention, apri`} onClick={() => open(d.d, d.rows)}>{formatDay(d.d)}</button>
          : formatDay(d.d)}</td>{series.map((s) => <td key={s}>{d.counts[s]}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

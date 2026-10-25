import { formatInt } from "@/lib/formatNumber";
import { LBL } from "@/lib/lens/core";
import { dailySeries, topDays } from "@/lib/lens/series";
import type { Days, LensFilters } from "@/lib/lens/filters";
import type { LensRow, Sentiment } from "@/lib/lens/types";
import { CLICK_CLS, clickableProps } from "./clickable";
import { SENT_COLOR } from "./colors";
import { SentimentLegend } from "./SentimentLegend";

const W = 700, H = 220, P = 30;
const ALL: Sentiment[] = ["positive", "neutral", "negative"];

/** Usage: <LineChart rows={rows} scaleRows={allRows} filters={ctx.filters} days={ctx.payload.days} series={["negative"]} title="Trend negativo" drill={ctx.drill} />
 *  Daily lines per sentiment over [filters.from, filters.to]; each day with data is clickable (mouse; the "Picchi" links
 *  and the sr-only table are the keyboard path). SVG scales with the container width. */
export function LineChart({ rows, scaleRows, filters, days, series, title, drill }: {
  rows: LensRow[]; scaleRows?: LensRow[]; filters: LensFilters; days: Days; series: Sentiment[]; title: string;
  drill: (title: string, rows: LensRow[]) => void;
}) {
  const daily = dailySeries(rows, filters, days, series);
  const peaks = topDays(rows, series, 3);
  // same vertical scale in every section: the busiest day of ANY sentiment (scaleRows = all the filtered rows),
  // so a negative line looks small next to the total instead of being zoomed to fill the box
  const scaleDaily = scaleRows ? dailySeries(scaleRows, filters, days, ALL) : daily;
  const max = Math.max(1, ...scaleDaily.flatMap((d) => (scaleRows ? ALL : series).map((s) => d.counts[s])));
  const n = daily.length;
  const x = (i: number) => P + (i * (W - 2 * P)) / Math.max(1, n - 1);
  const y = (v: number) => H - P - (v * (H - 2 * P)) / max;
  const wd = (W - 2 * P) / Math.max(1, n - 1);
  const step = Math.ceil(n / 10) || 1;
  const open = (d: string, rs: LensRow[]) => drill(`${title} · ${d}`, rs);
  const label = `${title}: andamento giornaliero di ${series.map((s) => LBL[s]).join(", ")}`;
  return (
    <div>
      <SentimentLegend only={series} />
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={label}>
        <line x1={P} y1={H - P} x2={W - P} y2={H - P} stroke="hsl(var(--border))" />
        {[1, 2, 3, 4].map((g) => {
          const v = Math.round((max * g) / 4);
          return (
            <g key={g}>
              <line x1={P} y1={y(v)} x2={W - P} y2={y(v)} stroke="hsl(var(--border))" strokeDasharray="3 4" />
              <text x={2} y={y(v) + 3} style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>{v}</text>
            </g>
          );
        })}
        {series.map((s) => {
          const pts = daily.map((d, i) => `${x(i)},${y(d.counts[s])}`);
          return n ? (
            <g key={s}>
              <polygon fill={SENT_COLOR[s]} fillOpacity={0.07} points={`${x(0)},${H - P} ${pts.join(" ")} ${x(n - 1)},${H - P}`} />
              <polyline fill="none" stroke={SENT_COLOR[s]} strokeWidth={2.4} strokeLinejoin="round" strokeLinecap="round" points={pts.join(" ")} />
            </g>
          ) : null;
        })}
        {daily.map((d, i) => i % step === 0 && (
          <text key={`l${d.d}`} x={x(i) - 12} y={H - P + 14} style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>{d.d.slice(5)}</text>
        ))}
        {daily.map((d, i) => d.rows.length > 0 && (
          <rect key={`h${d.d}`} {...clickableProps(`${d.d}: ${formatInt(d.rows.length)} mention`, () => open(d.d, d.rows))}
            tabIndex={-1} className={`${CLICK_CLS} fill-transparent hover:fill-primary/10`} x={x(i) - wd / 2} y={P - 10} width={wd} height={H - 2 * P + 10}>
            <title>{`${d.d}: ${d.rows.length} mention · clicca per i post`}</title>
          </rect>
        ))}
      </svg>
      <p className="mt-2 text-xs text-muted-foreground">
        Picchi:{" "}
        {peaks.map(([d, rs], i) => (
          <span key={d}>
            {i > 0 && ", "}
            <button type="button" className="font-semibold text-[hsl(var(--primary-2))] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring" onClick={() => open(d, rs)}>{d} ({formatInt(rs.length)})</button>
          </span>
        ))}
        {peaks.length === 0 && "nessuno"} · clicca un giorno del grafico per vedere i post
      </p>
      <table className="sr-only">
        <caption>{label}</caption>
        <thead><tr><th>Giorno</th>{series.map((s) => <th key={s}>{LBL[s]}</th>)}</tr></thead>
        <tbody>{daily.map((d) => <tr key={d.d}><td>{d.d}</td>{series.map((s) => <td key={s}>{d.counts[s]}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

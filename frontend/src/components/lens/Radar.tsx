import { CLICK_CLS, mouseClickProps } from "./clickable";

// Hand-drawn SVG radar (no chart library), like LineChart. Pieces inside the svg are mouse-only; the keyboard path is the
// sr-only table the caller renders next to it.

/** label width budget on each side (≈ 28 chars at 10px) and vertical room for the top/bottom labels */
export const LABEL_W = 168, LABEL_H = 26, LABEL_CHARS = 28;
const FONT = 10, CHAR_W = 5.6;

/** angle of axis i of n: axis 0 points up, then clockwise (svg y grows downwards) */
export function axisAngle(i: number, n: number): number {
  return -Math.PI / 2 + (2 * Math.PI * i) / Math.max(1, n);
}

/** point of value v on axis i: 0 = centre, max = full radius (values over max are clamped) */
export function radarPoint(i: number, n: number, v: number, max: number, r: number, cx: number, cy: number): [number, number] {
  const d = max > 0 ? (r * Math.min(Math.max(v, 0), max)) / max : 0;
  const a = axisAngle(i, n);
  return [cx + d * Math.cos(a), cy + d * Math.sin(a)];
}

export function truncateLabel(s: string, n = LABEL_CHARS): string {
  return s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s;
}

/** where an axis label goes: just outside the radius, anchored away from the centre so it never crosses the chart */
export function labelLayout(i: number, n: number, r: number, cx: number, cy: number, text: string) {
  const a = axisAngle(i, n);
  const c = Math.cos(a), s = Math.sin(a);
  const anchor: "start" | "middle" | "end" = c > 0.26 ? "start" : c < -0.26 ? "end" : "middle";
  const x = cx + (r + 8) * c;
  // baseline: below the point on the lower half, above on the upper half
  const y = cy + (r + 8) * s + (s > 0.26 ? FONT : s < -0.26 ? 0 : FONT / 3);
  const w = truncateLabel(text).length * CHAR_W;
  const x0 = anchor === "start" ? x : anchor === "end" ? x - w : x - w / 2;
  return { x, y, anchor, box: { x0, x1: x0 + w, y0: y - FONT, y1: y } };
}

/** fillOpacity/strokeWidth default to 0.15 / 1.8; series are drawn in order (the first one is underneath) */
export interface RadarSeries { name: string; color: string; values: number[]; fillOpacity?: number; strokeWidth?: number }

/** Usage: <Radar axes={["Prezzi", …]} series={[{ name: "Positivo", color, values }]} max={40} ticks={[10, 20, 30, 40]} format={(v) => `${v}%`} label="…" />
 *  Grid polygons per tick, radial axes, one filled polygon per series, clickable points and axis labels (mouse). */
export function Radar({ axes, series, max, ticks, format, label, size = 320, onPoint, onAxis, pointTitle, axisTitle, axisEnabled }: {
  axes: string[]; series: RadarSeries[]; max: number; ticks: number[]; format: (v: number) => string; label: string; size?: number;
  onPoint?: (series: number, axis: number) => void; onAxis?: (axis: number) => void;
  pointTitle?: (series: number, axis: number) => string; axisTitle?: (axis: number) => string; axisEnabled?: (axis: number) => boolean;
}) {
  const n = axes.length;
  const r = size / 2;
  const W = size + 2 * LABEL_W, H = size + 2 * LABEL_H;
  const cx = W / 2, cy = H / 2;
  const poly = (vals: number[]) => vals.map((v, i) => radarPoint(i, n, v, max, r, cx, cy).join(",")).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="mx-auto w-full" style={{ maxWidth: W }} role="img" aria-label={label}>
      {ticks.map((t) => (
        <polygon key={t} points={poly(axes.map(() => t))} fill="none" stroke="hsl(var(--border))" strokeDasharray={t === max ? undefined : "3 4"} />
      ))}
      {axes.map((_, i) => {
        const [x, y] = radarPoint(i, n, max, max, r, cx, cy);
        return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="hsl(var(--border))" />;
      })}
      {ticks.map((t) => {
        const [, y] = radarPoint(0, n, t, max, r, cx, cy);
        return <text key={`t${t}`} x={cx + 4} y={y + 10} style={{ fontSize: 9, fill: "hsl(var(--muted-foreground))" }}>{format(t)}</text>;
      })}
      {series.map((s) => (
        <polygon key={s.name} points={poly(s.values)} fill={s.color} fillOpacity={s.fillOpacity ?? 0.15} stroke={s.color} strokeWidth={s.strokeWidth ?? 1.8} strokeLinejoin="round" />
      ))}
      {series.map((s, si) => s.values.map((v, i) => {
        const [x, y] = radarPoint(i, n, v, max, r, cx, cy);
        const t = pointTitle?.(si, i) ?? `${axes[i]} · ${s.name}: ${format(v)}`;
        const click = onPoint && v > 0 ? mouseClickProps(t, () => onPoint(si, i)) : {};
        return (
          <circle key={`${s.name}${i}`} cx={x} cy={y} r={v > 0 ? 4 : 2.5} fill={s.color} stroke="hsl(var(--card))" strokeWidth={1}
            className={onPoint && v > 0 ? CLICK_CLS : undefined} {...click}>
            <title>{t}</title>
          </circle>
        );
      }))}
      {axes.map((a, i) => {
        const l = labelLayout(i, n, r, cx, cy, a);
        const on = onAxis && (axisEnabled?.(i) ?? true);
        const t = on ? axisTitle?.(i) ?? a : a;
        return (
          <text key={`l${i}`} x={l.x} y={l.y} textAnchor={l.anchor} className={on ? `${CLICK_CLS} hover:underline` : undefined}
            style={{ fontSize: FONT, fill: "hsl(var(--foreground))" }} {...(on ? mouseClickProps(t, () => onAxis(i)) : {})}>
            <title>{t}</title>
            {truncateLabel(a)}
          </text>
        );
      })}
    </svg>
  );
}

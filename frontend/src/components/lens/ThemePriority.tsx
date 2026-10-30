import { formatInt } from "@/lib/formatNumber";
import { niceScale } from "@/lib/lens/scale";
import { QUADRANT_LABEL } from "@/lib/lens/themeMap";
import type { Quadrant, ThemePoint, ThemePriority as Priority } from "@/lib/lens/themeMap";
import type { LensRow } from "@/lib/lens/types";
import { CLICK_CLS, mouseClickProps } from "./clickable";
import { ROVING_HINT, useRoving } from "./roving";

// Priority quadrant, hand-drawn SVG like Radar/LineChart. Bubbles inside the svg are mouse-only; the keyboard path is the
// sr-only table under it (buttons), which becomes visible when it takes the focus.

export const PW = 920, PH = 300;
export const PAD = { l: 44, r: 14, t: 12, b: 30 };
const FONT = 10, CHAR_W = 5.6, LABEL_CHARS = 22, MAX_LABELS = 8, TOP_BY_VOLUME = 5;

export interface Tick { v: number; at: number; label: string }
/** position in 0..1 along the axis + its ticks */
export interface AxisScale { log: boolean; pos: (v: number) => number; ticks: Tick[] }

const compact = (v: number) => (v >= 1_000_000 ? `${formatInt(v / 1_000_000)} mln` : v >= 1000 ? `${formatInt(v / 1000)}k` : formatInt(v));

/** volumes: logarithmic when the largest theme is ≥ 20× the smallest (otherwise the small ones pile up on the left) */
export function volumeAxis(volumes: number[]): AxisScale {
  const vs = volumes.filter((v) => v > 0);
  const max = Math.max(1, ...vs), min = vs.length ? Math.min(...vs) : 1;
  if (max / min >= 20) {
    const lo = Math.floor(Math.log10(min)), hi = Math.max(lo + 1, Math.ceil(Math.log10(max)));
    const pos = (v: number) => (Math.log10(Math.max(v, 10 ** lo)) - lo) / (hi - lo);
    const ticks = Array.from({ length: hi - lo + 1 }, (_, i) => 10 ** (lo + i)).map((v) => ({ v, at: pos(v), label: compact(v) }));
    return { log: true, pos, ticks };
  }
  const s = niceScale(max);
  const pos = (v: number) => Math.min(1, Math.max(0, v / s.max));
  return { log: false, pos, ticks: [0, ...s.ticks].map((v) => ({ v, at: pos(v), label: compact(v) })) };
}

/** share of negatives (0..1) on a round % scale, never above 100% */
export function negAxis(shares: number[]): AxisScale {
  const s = niceScale(Math.min(100, Math.max(0, ...shares.map((x) => x * 100))));
  const top = Math.min(100, s.max);
  const pos = (v: number) => Math.min(1, Math.max(0, (v * 100) / top));
  return { log: false, pos, ticks: [0, ...s.ticks.filter((t) => t <= 100)].map((v) => ({ v, at: v / top, label: `${v}%` })) };
}

/** area ∝ reach (radius ∝ square root); all equal when no theme has reach */
export function bubbleRadius(reach: number, maxReach: number): number {
  return maxReach > 0 ? 4 + 10 * Math.sqrt(Math.max(0, reach) / maxReach) : 7;
}

export function truncateName(s: string, n = LABEL_CHARS): string {
  return s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s;
}

export interface Box { x0: number; x1: number; y0: number; y1: number }
const overlaps = (a: Box, b: Box) => !(a.x1 <= b.x0 || b.x1 <= a.x0 || a.y1 <= b.y0 || b.y1 <= a.y0);

export interface Bubble { p: ThemePoint; cx: number; cy: number; r: number; label: { x: number; y: number; text: string; box: Box } | null }

export interface PriorityLayout { bubbles: Bubble[]; mx: number; my: number; x: AxisScale; y: AxisScale }

/** Bubble positions + labels. A name is written only for the largest themes and those «Da presidiare», and only where it
 *  does not hit a name already placed (above the bubble, else below); the others have it in the <title>. */
export function priorityLayout(pr: Priority): PriorityLayout {
  const x = volumeAxis(pr.points.map((p) => p.volume));
  const y = negAxis(pr.points.map((p) => p.negShare));
  const iw = PW - PAD.l - PAD.r, ih = PH - PAD.t - PAD.b;
  const px = (v: number) => PAD.l + x.pos(v) * iw;
  const py = (v: number) => PAD.t + (1 - y.pos(v)) * ih;
  const maxReach = Math.max(0, ...pr.points.map((p) => p.reach));
  const bubbles: Bubble[] = pr.points.map((p) => {
    const r = bubbleRadius(p.reach, maxReach);
    // keep the whole bubble inside the plot
    const cx = Math.min(PW - PAD.r - r, Math.max(PAD.l + r, px(p.volume)));
    const cy = Math.min(PH - PAD.b - r, Math.max(PAD.t + r, py(p.negShare)));
    return { p, cx, cy, r, label: null };
  });
  const wanted = bubbles
    .map((b, rank) => ({ b, rank }))
    .filter(({ b, rank }) => rank < TOP_BY_VOLUME || b.p.quadrant === "presidiare")
    .sort((a, b) => Number(b.b.p.quadrant === "presidiare") - Number(a.b.p.quadrant === "presidiare") || a.rank - b.rank);
  const placed: Box[] = [];
  for (const { b } of wanted) {
    if (placed.length >= MAX_LABELS) break;
    const text = truncateName(b.p.theme);
    const w = text.length * CHAR_W;
    const lx = Math.min(PW - PAD.r - w / 2, Math.max(PAD.l + w / 2, b.cx));
    for (const ly of [b.cy - b.r - 4, b.cy + b.r + FONT + 2]) {
      const box = { x0: lx - w / 2, x1: lx + w / 2, y0: ly - FONT, y1: ly + 2 };
      if (box.y0 < PAD.t || box.y1 > PH - PAD.b) continue;
      if (placed.some((o) => overlaps(o, box))) continue;
      placed.push(box);
      b.label = { x: lx, y: ly, text, box };
      break;
    }
  }
  return { bubbles, mx: px(pr.medianVolume), my: py(pr.medianNegShare), x, y };
}

const pctTxt = (v: number) => `${formatInt(Math.round(v * 100))}%`;
const BUBBLE_FILL: Record<Quadrant, string> = {
  presidiare: "hsl(var(--neg))",
  monitorare: "hsl(var(--primary-2))",
  forza: "hsl(var(--pos))",
  nicchia: "hsl(var(--neu-lens))",
};

/** one sentence for the aria-label: how many themes per quadrant and the first one to act on */
export function prioritySummary(pr: Priority): string {
  const n = (q: Quadrant) => pr.points.filter((p) => p.quadrant === q).length;
  const first = pr.points.find((p) => p.quadrant === "presidiare");
  return `Priorità dei temi: ${pr.points.length} temi. Da presidiare ${n("presidiare")}, da monitorare ${n("monitorare")}, `
    + `punti di forza ${n("forza")}, di nicchia ${n("nicchia")}.`
    + (first ? ` Il tema più grande da presidiare è ${first.theme} (${pctTxt(first.negShare)} di mention negative).` : "");
}

/** Usage: <ThemePriority data={themePriority(rows, themes)} drill={ctx.drill} /> */
export function ThemePriority({ data, drill }: { data: Priority; drill: (title: string, rows: LensRow[]) => void }) {
  const roving = useRoving(data.points.length);
  const L = priorityLayout(data);
  const { mx, my } = L;
  const x0 = PAD.l, x1 = PW - PAD.r, y0 = PAD.t, y1 = PH - PAD.b;
  const label = prioritySummary(data);
  const tip = (p: ThemePoint) => `${p.theme}: ${formatInt(p.volume)} mention, ${pctTxt(p.negShare)} negative, reach ${formatInt(p.reach)} · ${QUADRANT_LABEL[p.quadrant]} · clicca per leggerle`;
  const open = (p: ThemePoint) => drill(`Tema · ${p.theme}`, p.rows);
  const corner = { fontSize: 10, fontWeight: 500, letterSpacing: 0.4, fill: "hsl(var(--muted-foreground))" };
  // big bubbles first: the small ones stay on top and clickable
  const order = [...L.bubbles].sort((a, b) => b.r - a.r);
  return (
    <div className="relative min-w-0 overflow-hidden">
      <svg viewBox={`0 0 ${PW} ${PH}`} className="w-full" role="img" aria-label={label}>
        <rect x={mx} y={y0} width={x1 - mx} height={my - y0} fill="hsl(var(--neg))" fillOpacity={0.07} />
        <rect x={x0} y={y0} width={mx - x0} height={my - y0} fill="hsl(var(--neg))" fillOpacity={0.035} />
        <rect x={mx} y={my} width={x1 - mx} height={y1 - my} fill="hsl(var(--pos))" fillOpacity={0.05} />
        {L.y.ticks.map((t) => {
          const yy = y1 - t.at * (y1 - y0);
          return (
            <g key={`y${t.v}`}>
              <line x1={x0} y1={yy} x2={x1} y2={yy} stroke="hsl(var(--border))" strokeDasharray="3 4" />
              <text x={x0 - 6} y={yy + 3} textAnchor="end" style={{ fontSize: 9, fill: "hsl(var(--muted-foreground))" }}>{t.label}</text>
            </g>
          );
        })}
        {L.x.ticks.map((t) => (
          <text key={`x${t.v}`} x={x0 + t.at * (x1 - x0)} y={y1 + 14} textAnchor="middle" style={{ fontSize: 9, fill: "hsl(var(--muted-foreground))" }}>{t.label}</text>
        ))}
        <line x1={x0} y1={y1} x2={x1} y2={y1} stroke="hsl(var(--border))" />
        <line x1={mx} y1={y0} x2={mx} y2={y1} stroke="hsl(var(--muted-foreground))" strokeOpacity={0.5} strokeDasharray="4 3" />
        <line x1={x0} y1={my} x2={x1} y2={my} stroke="hsl(var(--muted-foreground))" strokeOpacity={0.5} strokeDasharray="4 3" />
        <text x={x1 - 6} y={y0 + 14} textAnchor="end" style={corner}>{QUADRANT_LABEL.presidiare}</text>
        <text x={x0 + 6} y={y0 + 14} style={corner}>{QUADRANT_LABEL.monitorare}</text>
        <text x={x1 - 6} y={y1 - 6} textAnchor="end" style={corner}>{QUADRANT_LABEL.forza}</text>
        <text x={x0 + 6} y={y1 - 6} style={corner}>{QUADRANT_LABEL.nicchia}</text>
        <text x={x1} y={PH - 4} textAnchor="end" style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>
          mention del tema{L.x.log ? " (scala logaritmica)" : ""} →
        </text>
        <text x={12} y={y0 + (y1 - y0) / 2} transform={`rotate(-90 12 ${y0 + (y1 - y0) / 2})`} textAnchor="middle"
          style={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}>% mention negative →</text>
        {order.map((b) => (
          <circle key={b.p.theme} cx={b.cx} cy={b.cy} r={b.r} fill={BUBBLE_FILL[b.p.quadrant]} fillOpacity={0.4}
            stroke={BUBBLE_FILL[b.p.quadrant]} strokeWidth={1} className={`${CLICK_CLS} hover:brightness-110`} {...mouseClickProps(tip(b.p), () => open(b.p))}>
            <title>{tip(b.p)}</title>
          </circle>
        ))}
        {L.bubbles.map((b) => b.label && (
          <text key={`l${b.p.theme}`} x={b.label.x} y={b.label.y} textAnchor="middle" pointerEvents="none"
            style={{ fontSize: FONT, fontWeight: 500, fill: "hsl(var(--foreground))", stroke: "hsl(var(--card))", strokeWidth: 3, paintOrder: "stroke" }}>
            {b.label.text}
          </text>
        ))}
      </svg>
      <table className="sr-only focus-within:not-sr-only focus-within:mt-2 focus-within:text-xs">
        <caption>Priorità dei temi<span className="sr-only">. {ROVING_HINT}</span></caption>
        <thead><tr><th scope="col">Tema</th><th scope="col">Mention</th><th scope="col">% negative</th><th scope="col">Reach</th><th scope="col">Quadrante</th></tr></thead>
        <tbody>{data.points.map((p, i) => (
          <tr key={p.theme}>
            <th scope="row">
              <button type="button" {...roving.props(i)} className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                aria-label={`${p.theme}: ${formatInt(p.volume)} mention, apri`} onClick={() => open(p)}>{p.theme}</button>
            </th>
            <td>{formatInt(p.volume)}</td>
            <td>{pctTxt(p.negShare)}</td>
            <td>{formatInt(p.reach)}</td>
            <td>{QUADRANT_LABEL[p.quadrant]}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}

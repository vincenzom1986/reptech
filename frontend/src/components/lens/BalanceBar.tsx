import { formatInt } from "@/lib/formatNumber";
import { LBL } from "@/lib/lens/core";
import type { Sentiment } from "@/lib/lens/types";
import { SENT_COLOR } from "./colors";
import { deltaBadge, neutralTone } from "./delta";
import type { DeltaBadge } from "./delta";

/** Bar order: from bad to good, read left to right. */
const ORDER: Sentiment[] = ["negative", "neutral", "positive"];
/** a segment with at least one mention is never thinner than this (% of the bar, proportional part) */
export const MIN_SEGMENT_WIDTH = 4;
/** gap between segments (px) and the largest minimum a segment asks for (px); the minimum never exceeds a third of the bar */
export const SEGMENT_GAP_PX = 6;
export const SEGMENT_MIN_PX = 112;
/** CSS twin of segmentMinPx: three minimums plus the two gaps always fit the bar, at any width */
const MIN_WIDTH_CSS = `min(${SEGMENT_MIN_PX}px, calc((100% - ${2 * SEGMENT_GAP_PX}px) / 3))`;

export interface BalanceSegment { s: Sentiment; count: number; pct: number; width: number }

/** Usage: balanceSegments(sc(rows)) → [{ s: "negative", count, pct, width }, …neutral, …positive]
 *  `pct`: whole numbers that always add up to 100 (largest remainder); `width`: share of the bar in %,
 *  with MIN_SEGMENT_WIDTH for every segment > 0. All zero → every value 0. */
export function balanceSegments(counts: Record<Sentiment, number>): BalanceSegment[] {
  const n = ORDER.map((s) => Math.max(0, counts[s] || 0));
  const total = n.reduce((a, b) => a + b, 0);
  if (!total) return ORDER.map((s) => ({ s, count: 0, pct: 0, width: 0 }));
  const raw = n.map((c) => (100 * c) / total);
  // whole percentages: floor, then the missing points go to the largest remainders
  const pct = raw.map(Math.floor);
  let left = 100 - pct.reduce((a, b) => a + b, 0);
  for (const i of raw.map((_, i) => i).sort((a, b) => (raw[b] - Math.floor(raw[b])) - (raw[a] - Math.floor(raw[a])) || a - b)) {
    if (left <= 0) break;
    if (n[i] > 0) { pct[i]++; left--; }
  }
  // widths: thin segments get the minimum, the others share what is left in proportion
  const width = raw.slice();
  const pinned = new Set<number>();
  for (let changed = true; changed;) {
    changed = false;
    const free = width.map((_, i) => i).filter((i) => n[i] > 0 && !pinned.has(i));
    const room = 100 - MIN_SEGMENT_WIDTH * pinned.size;
    const base = free.reduce((a, i) => a + raw[i], 0);
    for (const i of free) width[i] = base ? (room * raw[i]) / base : 0;
    for (const i of free) if (width[i] < MIN_SEGMENT_WIDTH && free.length > 1) { pinned.add(i); changed = true; }
    for (const i of pinned) width[i] = MIN_SEGMENT_WIDTH;
  }
  return ORDER.map((s, i) => ({ s, count: n[i], pct: pct[i], width: width[i] }));
}

/** "21%", or "<1%" for a segment with mentions whose whole percentage rounds to 0 */
export const pctLabel = (seg: BalanceSegment): string => (seg.count > 0 && seg.pct === 0 ? "<1%" : `${seg.pct}%`);

/** delta of each sentiment vs the previous window (null without one); for Negativo fewer is better, for Neutro neither (grey) */
export function balanceDeltas(counts: Record<Sentiment, number>, prev: Record<Sentiment, number> | null | undefined): Record<Sentiment, DeltaBadge | null> {
  const d = (s: Sentiment) => (prev ? deltaBadge(counts[s], prev[s], "n", s === "negative") : null);
  return { negative: d("negative"), neutral: neutralTone(d("neutral")), positive: d("positive") };
}

/** minimum width of one segment for a bar `containerPx` wide (mirror of MIN_WIDTH_CSS) */
export const segmentMinPx = (containerPx: number) => Math.min(SEGMENT_MIN_PX, (containerPx - 2 * SEGMENT_GAP_PX) / 3);

/** pixel width of each segment in a bar `containerPx` wide: the same rule as the CSS flex
 *  (grow ∝ width with basis 0, never below segmentMinPx; empty segments sit at the minimum). */
export function layoutSegments(containerPx: number, segs: BalanceSegment[]): number[] {
  const min = segmentMinPx(containerPx);
  const room = containerPx - 2 * SEGMENT_GAP_PX;
  const out = segs.map(() => min);
  const frozen = new Set(segs.map((s, i) => (s.count ? -1 : i)).filter((i) => i >= 0));
  for (let changed = true; changed;) {
    changed = false;
    const free = segs.map((_, i) => i).filter((i) => !frozen.has(i));
    const space = room - min * frozen.size;
    const grow = free.reduce((a, i) => a + segs[i].width, 0);
    for (const i of free) out[i] = grow ? (space * segs[i].width) / grow : min;
    for (const i of free) if (out[i] < min) { out[i] = min; frozen.add(i); changed = true; }
  }
  return out;
}

const TEXT_CLS: Record<Sentiment, string> = { negative: "text-neg", positive: "text-pos", neutral: "text-[hsl(var(--neu-text))]" };
const TONE = { up: "text-pos", down: "text-neg", flat: "text-muted-foreground" } as const;
const deltaWords = (d: DeltaBadge) => (d.text.startsWith("=") ? "invariato" : `${d.text.startsWith("▲") ? "più" : "meno"} ${d.text.slice(2)}`);
/** the number shrinks with its segment (container query units) so a 6-digit count stays on one line even at 300px */
const NUMBER_FONT = "min(1.125rem, 22cqi)";
/** wrap anywhere instead of spilling out of a narrow segment */
const WRAP = "block max-w-full [overflow-wrap:anywhere]";

/** Usage: <BalanceBar counts={sc(rows)} prev={sc(prev.rows)} selected={tab} onSelect={setTab} controls={regionId} />  (Sentiment: a toggle, aria-pressed)
 *          <BalanceBar counts={sc(rows)} prev={…} onSelect={(s) => go(...)} />                                         (Sintesi: opens Sentiment on that tab)
 *  Three proportional segments Negativo · Neutro · Positivo with the real number, the % and the delta, each a real button. */
export function BalanceBar({ counts, prev, selected, onSelect, controls, label = "Bilancia del sentiment" }: {
  counts: Record<Sentiment, number>; prev?: Record<Sentiment, number> | null; selected?: Sentiment; onSelect: (s: Sentiment) => void;
  /** id of the content region the toggle drives (aria-controls) */
  controls?: string; label?: string;
}) {
  const toggle = selected !== undefined;
  const segs = balanceSegments(counts);
  const deltas = balanceDeltas(counts, prev);
  return (
    <div role="group" aria-label={label} className="flex w-full" style={{ gap: SEGMENT_GAP_PX }}>
      {segs.map((seg) => {
        const { s, count, width } = seg;
        const pressed = toggle && selected === s;
        const d = deltas[s];
        const name = `${LBL[s]}: ${formatInt(count)} mention, ${pctLabel(seg)}${d ? `, ${deltaWords(d)} rispetto al periodo precedente` : ""}${toggle ? "" : ". Apri Sentiment"}`;
        return (
          <button key={s} type="button" aria-label={name} title={name} onClick={() => onSelect(s)}
            {...(toggle ? { "aria-pressed": pressed, "aria-controls": controls } : {})}
            style={{ flex: count ? `${width} 1 0%` : "0 0 0%", minWidth: MIN_WIDTH_CSS, containerType: "inline-size" }}
            className={`flex min-w-0 flex-col items-start gap-1 overflow-hidden rounded-xl border-2 px-2.5 pb-2 pt-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${pressed ? "border-foreground/60 bg-muted" : "border-transparent hover:border-border hover:bg-muted/40"}`}>
            <span aria-hidden="true" className={`block w-full rounded-md ${pressed ? "h-3.5" : "h-2.5"}`}
              style={count ? { background: SENT_COLOR[s] } : { background: "hsl(var(--muted))" }} />
            <span aria-hidden="true" className={`${WRAP} text-xs font-semibold ${TEXT_CLS[s]}`}>{LBL[s]}</span>
            <span aria-hidden="true" className={`${WRAP} font-display font-semibold tabular-nums leading-none text-foreground`} style={{ fontSize: NUMBER_FONT }}>{formatInt(count)}</span>
            <span aria-hidden="true" className={`${WRAP} text-xs tabular-nums text-muted-foreground`}>{pctLabel(seg)}</span>
            {d && <span aria-hidden="true" className={`${WRAP} text-[11.5px] font-bold tabular-nums ${TONE[d.tone]}`}>{d.text}</span>}
          </button>
        );
      })}
    </div>
  );
}

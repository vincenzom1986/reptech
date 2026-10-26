import { pct } from "./core";
import { countWord } from "./insights";
import { niceScale } from "./scale";
import type { LensRow } from "./types";

// Brand radars: how each tracked brand sits on every theme, split positive / negative. Pure, computed in the browser.

export type RadarMode = "share" | "count";

export interface RadarAxis {
  theme: string;
  /** mentions of the brand on this theme, per sentiment and in total (null sentiment is in total only) */
  pos: number;
  neg: number;
  neu: number;
  total: number;
  /** what the chart draws: the count (mode count) or the % of ALL the brand's mentions (mode share) */
  posValue: number;
  negValue: number;
  /** all the brand's mentions on this theme, same unit (the grey shape under the two sentiments) */
  totalValue: number;
}

export interface BrandRadar {
  brand: string;
  /** mentions of the brand */
  total: number;
  /** mentions of the brand with no theme */
  untagged: number;
  axes: RadarAxis[];
}

export interface BrandRadars {
  radars: BrandRadar[];
  /** tracked brands with no mention in the rows */
  noMentions: string[];
  /** common scale for every radar (round) and its grid ticks */
  max: number;
  ticks: number[];
  /** themes left out by maxAxes (the ones with fewest mentions) */
  hidden: number;
}

/** Minimum mentions of the brand on a theme before the summary compares it. */
export const SUMMARY_MIN = 5;

const share = (n: number, total: number) => (total ? Math.round((1000 * n) / total) / 10 : 0);

/** One radar per brand with ≥1 mention; axes = every theme, by total volume over all brands (ties by name), same scale for all. */
export function brandRadars(rows: LensRow[], brands: string[], themes: string[], mode: RadarMode, maxAxes = Infinity): BrandRadars {
  const set = new Set(brands);
  // per brand: totals and per-theme counts
  const per = new Map<string, { total: number; untagged: number; th: Map<string, { pos: number; neg: number; neu: number; total: number }> }>();
  for (const b of brands) per.set(b, { total: 0, untagged: 0, th: new Map() });
  const volume = new Map<string, number>(themes.map((t) => [t, 0]));
  for (const r of rows) {
    for (const b of new Set(r.pr)) {
      if (!set.has(b)) continue;
      const p = per.get(b)!;
      p.total++;
      const ts = [...new Set(r.t)].filter((t) => volume.has(t));
      if (!ts.length) p.untagged++;
      for (const t of ts) {
        volume.set(t, volume.get(t)! + 1);
        const c = p.th.get(t) ?? { pos: 0, neg: 0, neu: 0, total: 0 };
        c.total++;
        if (r.s === "positive") c.pos++;
        else if (r.s === "negative") c.neg++;
        else if (r.s === "neutral") c.neu++;
        p.th.set(t, c);
      }
    }
  }
  const order = [...volume.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "it")).map(([t]) => t);
  const shown = order.slice(0, Math.max(0, maxAxes));
  const radars: BrandRadar[] = [];
  const noMentions: string[] = [];
  for (const b of brands) {
    const p = per.get(b)!;
    if (!p.total) { noMentions.push(b); continue; }
    const axes = shown.map((theme): RadarAxis => {
      const c = p.th.get(theme) ?? { pos: 0, neg: 0, neu: 0, total: 0 };
      const v = (n: number) => (mode === "share" ? share(n, p.total) : n);
      return { theme, ...c, posValue: v(c.pos), negValue: v(c.neg), totalValue: v(c.total) };
    });
    radars.push({ brand: b, total: p.total, untagged: p.untagged, axes });
  }
  radars.sort((a, b) => b.total - a.total || a.brand.localeCompare(b.brand, "it"));
  const top = Math.max(0, ...radars.flatMap((r) => r.axes.flatMap((a) => [a.posValue, a.negValue, a.totalValue])));
  let { max, ticks } = niceScale(top);
  // a share never goes past 100%
  if (mode === "share" && max > 100) { max = 100; ticks = [25, 50, 75, 100]; }
  return { radars, noMentions, max, ticks, hidden: order.length - shown.length };
}

/** Deterministic Italian sentence. Every % is on the brand's mentions ON THAT THEME (the denominator is stated); only themes with
 *  ≥ SUMMARY_MIN mentions. Strongest = highest positive share, most criticized = highest negative share on another theme. */
export function brandSummary(radar: BrandRadar): string {
  const ok = radar.axes.filter((a) => a.total >= SUMMARY_MIN);
  if (!ok.length) return `Troppo poche mention per confrontare i temi (servono almeno ${SUMMARY_MIN} mention su un tema).`;
  const ranked = (k: "pos" | "neg") =>
    ok.filter((a) => a[k] > 0).sort((a, b) => b[k] / b.total - a[k] / a.total || b.total - a.total || a.theme.localeCompare(b.theme, "it"));
  const p = ranked("pos")[0];
  const negs = ranked("neg");
  const n = negs.find((a) => a.theme !== p?.theme);
  const on = (a: RadarAxis) => `su ${countWord(a.total, "mention", "mention")} del brand sul tema`;
  // the only criticized theme is also the strongest: one sentence for that theme
  if (p && !n && negs.length) return `Su ${p.theme} le mention sono divise: ${pct(p.pos, p.total)} positive, ${pct(p.neg, p.total)} negative (${on(p)}).`;
  return [
    p ? `Più forte su ${p.theme}: ${pct(p.pos, p.total)} positive ${on(p)}` : "Nessun tema con mention positive",
    n ? `Più criticato su ${n.theme}: ${pct(n.neg, n.total)} negative ${on(n)}` : "Nessun tema con mention negative",
  ].join(" · ");
}

/** One line for a brand whose radar cannot be drawn (fewer than 3 themes, or no theme on its mentions). */
export function brandLine(radar: BrandRadar): string {
  const withData = radar.axes.filter((a) => a.total > 0);
  if (!withData.length) return `${countWord(radar.untagged, "mention senza tema", "mention senza tema")}: nessun tema da posizionare.`;
  return withData
    .map((a) => `${a.theme}: ${countWord(a.total, "mention", "mention")}, ${countWord(a.pos, "positiva", "positive")}, ${countWord(a.neg, "negativa", "negative")}`)
    .join(" · ");
}

import type { LensParent, LensRow, Sentiment } from "./types";
import type { Days, LensFilters } from "./filters";
import { shiftDay, spanDays } from "./filters";
import { ranked, sc } from "./core";

// Data shaping for the widgets (VeraLab lineChart/people/threads/crossTab inputs).

const MAX_DAYS = 3660;

/** one point per day of [from,to] (days with no data = 0) for each requested sentiment */
export function dailySeries(rows: LensRow[], f: LensFilters, days: Days, series: Sentiment[]): { d: string; counts: Record<Sentiment, number>; rows: LensRow[] }[] {
  const from = f.from || days?.first || "";
  const to = f.to || days?.last || "";
  if (!from || !to || from > to) return [];
  const n = Math.min(spanDays(from, to), MAX_DAYS);
  const out = new Map<string, { d: string; counts: Record<Sentiment, number>; rows: LensRow[] }>();
  for (let i = 0; i < n; i++) {
    const d = shiftDay(from, i);
    out.set(d, { d, counts: { positive: 0, neutral: 0, negative: 0 }, rows: [] });
  }
  for (const r of rows) {
    if (!r.s || !series.includes(r.s)) continue;
    const p = out.get(r.d);
    if (!p) continue;
    p.counts[r.s]++;
    p.rows.push(r);
  }
  return [...out.values()];
}

/** the busiest days (default 3) with their rows (for "Picchi: …"); ties keep chronological order */
export function topDays(rows: LensRow[], series: Sentiment[], n = 3): [string, LensRow[]][] {
  const by = new Map<string, LensRow[]>();
  for (const r of rows) {
    if (!r.s || !series.includes(r.s) || !r.d) continue;
    const l = by.get(r.d);
    if (l) l.push(r);
    else by.set(r.d, [r]);
  }
  return [...by].sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : 1)).slice(0, n);
}

export interface PersonRow { author: string; rows: LensRow[]; mentions: number; maxReach: number; channel: string; example: LensRow }
/** Promoter (positive) / Detractor (negative): top 25 authors by number of mentions of that sentiment; authors with "" excluded */
export function people(rows: LensRow[], s: Sentiment): PersonRow[] {
  return ranked(rows.filter((r) => r.s === s && r.a), "a")
    .slice(0, 25)
    .map(([author, rs]) => {
      const example = rs.reduce((m, x) => (x.i > m.i ? x : m));
      return { author, rows: rs, mentions: rs.length, maxReach: Math.max(...rs.map((x) => x.r)), channel: example.p, example };
    });
}

export interface ThreadRow { key: string; parent: LensParent | null; rows: LensRow[]; counts: Record<Sentiment, number> }
/** replies grouped by parent (tu), top 25 by number of replies */
export function threads(rows: LensRow[], parents: Record<string, LensParent>): ThreadRow[] {
  return ranked(rows.filter((r) => r.reply && r.tu), "tu")
    .slice(0, 25)
    .map(([key, rs]) => ({ key, parent: parents[key] ?? null, rows: rs, counts: sc(rs) }));
}

/** months present in the rows, ascending ("2026-09") */
export function monthsOf(rows: LensRow[]): string[] {
  return [...new Set(rows.filter((r) => r.d).map((r) => r.d.slice(0, 7)))].sort();
}
/** row.d.slice(0,7) grouping used by the monthly tables */
export function byMonth(rows: LensRow[]): Map<string, LensRow[]> {
  const g = new Map<string, LensRow[]>();
  for (const r of rows) {
    if (!r.d) continue;
    const m = r.d.slice(0, 7);
    const l = g.get(m);
    if (l) l.push(r);
    else g.set(m, [r]);
  }
  return g;
}

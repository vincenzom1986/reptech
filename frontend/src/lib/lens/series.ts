import type { LensOwner, LensParent, LensRow, Sentiment } from "./types";
import { safeHttpUrl } from "../safeUrl";
import type { Days, LensFilters } from "./filters";
import { shiftDay, spanDays } from "./filters";
import { ranked, sc, sumReach } from "./core";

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

/** neutral mentions flagged as questions: the questions tile, the «Domande degli utenti» table and the Neutro Insight */
export const neutralQuestions = (rows: LensRow[]): LensRow[] => rows.filter((r) => r.s === "neutral" && r.q === true);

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

export interface ThreadRow {
  key: string; parent: LensParent | null; rows: LensRow[]; counts: Record<Sentiment, number>;
  /** account that owns the post: parents[key].a, else the most frequent `ow` of its replies shown as owners[].n; "" when unknown */
  owner: string;
  /** link of the post: parents[key].u, else the url of a reply without its "#…" fragment (http/https only); "" when none */
  url: string;
  reach: number;
}

/** "https://www.instagram.com/p/ABC/#18012345" -> "https://www.instagram.com/p/ABC/" (http/https only, else "") */
export function postUrlOf(u: string): string {
  const i = u.indexOf("#");
  return safeHttpUrl(i >= 0 ? u.slice(0, i) : u) ?? "";
}

function replyUrl(rs: LensRow[]): string {
  for (const r of rs) {
    const u = r.u ? postUrlOf(r.u) : "";
    if (u) return u;
  }
  return "";
}

function topOwner(rs: LensRow[]): string {
  const n = new Map<string, number>();
  for (const r of rs) if (r.ow) n.set(r.ow, (n.get(r.ow) ?? 0) + 1);
  let best = "";
  let bc = 0;
  for (const [k, c] of n) if (c > bc || (c === bc && k < best)) { best = k; bc = c; }
  return best;
}

/** replies grouped by parent (tu), top `limit` (default 25) by number of replies */
export function threads(rows: LensRow[], parents: Record<string, LensParent>, limit = 25, owners: LensOwner[] = []): ThreadRow[] {
  return threadGroups(rows, parents, limit, owners).list;
}

/** replies grouped by parent (tu): the top `limit` threads and how many threads there are in all.
 *  `owners` (payload.owners) gives the spelling to show for an owner key, so the same account reads the same in every row. */
export function threadGroups(rows: LensRow[], parents: Record<string, LensParent>, limit = 50, owners: LensOwner[] = []): { list: ThreadRow[]; total: number } {
  const names = new Map(owners.map((o) => [o.k, o.n]));
  const all = ranked(rows.filter((r) => r.reply && r.tu), "tu");
  const list = all.slice(0, limit).map(([key, rs]) => {
    const parent = parents[key] ?? null;
    const ow = topOwner(rs);
    return {
      key, parent, rows: rs, counts: sc(rs), reach: sumReach(rs),
      owner: parent?.a || (ow ? names.get(ow) ?? ow : ""),
      url: safeHttpUrl(parent?.u ?? "") ?? replyUrl(rs),
    };
  });
  return { list, total: all.length };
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

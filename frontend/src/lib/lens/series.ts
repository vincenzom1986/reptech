import type { LensParent, LensRow, Sentiment } from "./types";
import type { Days, LensFilters } from "./filters";

// Data shaping for the widgets (VeraLab lineChart/people/threads/crossTab inputs). IMPLEMENTED BY: lens-lib agent.

/** one point per day of [from,to] (days with no data = 0) for each requested sentiment */
export function dailySeries(_rows: LensRow[], _f: LensFilters, _days: Days, _series: Sentiment[]): { d: string; counts: Record<Sentiment, number>; rows: LensRow[] }[] { throw new Error("not implemented"); }
/** the 3 busiest days with their rows (for "Picchi: …") */
export function topDays(_rows: LensRow[], _series: Sentiment[], _n?: number): [string, LensRow[]][] { throw new Error("not implemented"); }
export interface PersonRow { author: string; rows: LensRow[]; mentions: number; maxReach: number; channel: string; example: LensRow }
/** Promoter (positive) / Detractor (negative): top 25 authors by number of mentions of that sentiment; authors with "" excluded */
export function people(_rows: LensRow[], _s: Sentiment): PersonRow[] { throw new Error("not implemented"); }
export interface ThreadRow { key: string; parent: LensParent | null; rows: LensRow[]; counts: Record<Sentiment, number> }
/** replies grouped by parent (tu), top 25 by number of replies */
export function threads(_rows: LensRow[], _parents: Record<string, LensParent>): ThreadRow[] { throw new Error("not implemented"); }
/** months present in the rows, ascending ("2026-09") */
export function monthsOf(_rows: LensRow[]): string[] { throw new Error("not implemented"); }
/** row.d.slice(0,7) grouping used by the monthly tables */
export function byMonth(_rows: LensRow[]): Map<string, LensRow[]> { throw new Error("not implemented"); }

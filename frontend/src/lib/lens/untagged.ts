import { formatInt } from "@/lib/formatNumber";
import type { LensRow } from "./types";

/** the notice appears when at least this share of the posts has no theme */
export const UNTAGGED_NOTICE_MIN = 0.2;

/** Share of the dated mentions with no theme, always (no 20% threshold). null when there are no themes or no rows. */
export function untaggedCoverage(rows: LensRow[], themeCount: number): { untagged: number; total: number; pct: number } | null {
  if (themeCount === 0 || rows.length === 0) return null;
  const untagged = rows.filter((r) => r.t.length === 0).length;
  return { untagged, total: rows.length, pct: Math.round((100 * untagged) / rows.length) };
}

/** Posts that fell in none of the project's themes. null = nothing to say (no themes generated, or few untagged posts). */
export function untaggedThemes(rows: LensRow[], themeCount: number): { count: number; pct: number } | null {
  if (themeCount === 0 || rows.length === 0) return null;
  const c = untaggedCoverage(rows, themeCount);
  if (!c || c.untagged / c.total < UNTAGGED_NOTICE_MIN) return null;
  return { count: c.untagged, pct: c.pct };
}

/** «32% delle mention con data senza nessun tema (2.767 di 8.589)» — same rounding as the workspace banner */
export function untaggedSentence(untagged: number, total: number): string {
  const pct = total > 0 ? Math.round((100 * untagged) / total) : 0;
  return `${pct}% delle mention con data senza nessun tema (${formatInt(untagged)} di ${formatInt(total)})`;
}

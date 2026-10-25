import type { LensRow } from "./types";

/** the notice appears when at least this share of the posts has no theme */
export const UNTAGGED_NOTICE_MIN = 0.2;

/** Posts that fell in none of the project's themes. null = nothing to say (no themes generated, or few untagged posts). */
export function untaggedThemes(rows: LensRow[], themeCount: number): { count: number; pct: number } | null {
  if (themeCount === 0 || rows.length === 0) return null;
  const count = rows.filter((r) => r.t.length === 0).length;
  if (count / rows.length < UNTAGGED_NOTICE_MIN) return null;
  return { count, pct: Math.round((100 * count) / rows.length) };
}

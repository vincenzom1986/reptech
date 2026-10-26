import type { LensRow } from "./types";

// Theme map: where to act (priority quadrant), which themes travel together (co-themes) and the theme × theme matrix.
// Pure, computed in the browser from the compact rows. A mention with several themes counts in each of them.

export type Quadrant = "presidiare" | "monitorare" | "forza" | "nicchia";

export const QUADRANT_LABEL: Record<Quadrant, string> = {
  presidiare: "Da presidiare",
  monitorare: "Da monitorare",
  forza: "Punti di forza",
  nicchia: "Di nicchia",
};

export interface ThemePoint {
  theme: string;
  /** mentions of the theme (rows without sentiment included) */
  volume: number;
  neg: number;
  /** neg / volume, 0..1 */
  negShare: number;
  /** sum of the reach of the theme's mentions */
  reach: number;
  quadrant: Quadrant;
  rows: LensRow[];
}

export interface ThemePriority {
  /** themes with at least one mention, largest first */
  points: ThemePoint[];
  medianVolume: number;
  medianNegShare: number;
}

/** median; the mean of the two middle values when the count is even; 0 for an empty list */
export function median(values: number[]): number {
  if (!values.length) return 0;
  const s = [...values].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** rows of each theme, in the order of `themes` (themes absent from the list are ignored) */
function rowsByTheme(rows: LensRow[], themes: string[]): Map<string, LensRow[]> {
  const by = new Map<string, LensRow[]>(themes.map((t) => [t, []]));
  for (const r of rows) for (const t of new Set(r.t)) by.get(t)?.push(r);
  return by;
}

/** «high» means strictly above the median: a theme on the line goes to the lower / left side,
 *  so a theme with no negative mention is never «Da presidiare» / «Da monitorare». */
export function quadrantOf(volume: number, negShare: number, medianVolume: number, medianNegShare: number): Quadrant {
  const big = volume > medianVolume, bad = negShare > medianNegShare;
  return bad ? (big ? "presidiare" : "monitorare") : big ? "forza" : "nicchia";
}

export function themePriority(rows: LensRow[], themes: string[]): ThemePriority {
  const base = [...rowsByTheme(rows, themes)]
    .filter(([, rs]) => rs.length > 0)
    .map(([theme, rs]) => {
      const neg = rs.filter((r) => r.s === "negative").length;
      return { theme, volume: rs.length, neg, negShare: neg / rs.length, reach: rs.reduce((a, r) => a + Math.max(0, r.r || 0), 0), rows: rs };
    })
    .sort((a, b) => b.volume - a.volume || a.theme.localeCompare(b.theme));
  const medianVolume = median(base.map((p) => p.volume));
  const medianNegShare = median(base.map((p) => p.negShare));
  return {
    points: base.map((p) => ({ ...p, quadrant: quadrantOf(p.volume, p.negShare, medianVolume, medianNegShare) })),
    medianVolume,
    medianNegShare,
  };
}

export interface CoTheme {
  theme: string;
  /** mentions that have both the chosen theme and this one */
  shared: number;
  pos: number;
  neu: number;
  neg: number;
  /** shared / mentions of the chosen theme, 0..1 */
  shareOfTheme: number;
  rows: LensRow[];
}

/** the other themes found in the mentions of `theme`, most shared mentions first */
export function coThemes(rows: LensRow[], theme: string): CoTheme[] {
  const mine = rows.filter((r) => r.t.includes(theme));
  const by = new Map<string, LensRow[]>();
  for (const r of mine) for (const t of new Set(r.t)) {
    if (t === theme) continue;
    const list = by.get(t);
    if (list) list.push(r); else by.set(t, [r]);
  }
  return [...by].map(([t, rs]) => ({
    theme: t,
    shared: rs.length,
    pos: rs.filter((r) => r.s === "positive").length,
    neu: rs.filter((r) => r.s === "neutral").length,
    neg: rs.filter((r) => r.s === "negative").length,
    shareOfTheme: mine.length ? rs.length / mine.length : 0,
    rows: rs,
  })).sort((a, b) => b.shared - a.shared || a.theme.localeCompare(b.theme));
}

export interface MatrixCell {
  count: number;
  neg: number;
  /** neg / count, 0 when count is 0 */
  negShare: number;
  rows: LensRow[];
}

export interface ThemeMatrix {
  /** the themes shown (largest first, at most `max`) */
  themes: string[];
  /** cells[i][j]: mentions with both themes; on the diagonal all the mentions of the theme */
  cells: MatrixCell[][];
  /** largest count off the diagonal (0 when no two themes share a mention) */
  maxOffDiagonal: number;
  /** themes with mentions left out by `max` */
  hidden: number;
}

/** share of negatives among the shared mentions from which a cell is drawn red */
export const MATRIX_NEG_THRESHOLD = 0.4;

export function themeMatrix(rows: LensRow[], themes: string[], max = 14): ThemeMatrix {
  const ranked = [...rowsByTheme(rows, themes)]
    .filter(([, rs]) => rs.length > 0)
    .sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
  const shown = ranked.slice(0, Math.max(0, max)).map(([t]) => t);
  const idx = new Map(shown.map((t, i) => [t, i]));
  const cells: MatrixCell[][] = shown.map(() => shown.map(() => ({ count: 0, neg: 0, negShare: 0, rows: [] as LensRow[] })));
  for (const r of rows) {
    const ids = [...new Set(r.t)].map((t) => idx.get(t)).filter((i): i is number => i !== undefined);
    for (const i of ids) for (const j of ids) {
      const c = cells[i][j];
      c.count++;
      if (r.s === "negative") c.neg++;
      c.rows.push(r);
    }
  }
  let maxOffDiagonal = 0;
  cells.forEach((line, i) => line.forEach((c, j) => {
    c.negShare = c.count ? c.neg / c.count : 0;
    if (i !== j) maxOffDiagonal = Math.max(maxOffDiagonal, c.count);
  }));
  return { themes: shown, cells, maxOffDiagonal, hidden: ranked.length - shown.length };
}

/** 0..1 intensity of an off-diagonal cell (0 when nothing is shared anywhere) */
export function cellIntensity(count: number, maxOffDiagonal: number): number {
  return maxOffDiagonal > 0 ? Math.min(1, count / maxOffDiagonal) : 0;
}

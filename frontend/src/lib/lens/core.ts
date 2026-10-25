import type { LensRow, Sentiment } from "./types";

// Building blocks ported from the VeraLab dashboard (sc, net, pct, group, ranked).

export const SENT: Sentiment[] = ["positive", "neutral", "negative"];
export const LBL: Record<Sentiment, string> = { positive: "Positivo", neutral: "Neutro", negative: "Negativo" };

/** counts per sentiment; rows with s === null are not counted */
export function sc(rows: LensRow[]): Record<Sentiment, number> {
  const c: Record<Sentiment, number> = { positive: 0, neutral: 0, negative: 0 };
  for (const r of rows) if (r.s && r.s in c) c[r.s]++;
  return c;
}
/** net sentiment in points: round(100*(p-n)/(p+n)); null when p+n === 0 */
export function netN(p: number, n: number): number | null {
  return p + n ? Math.round((100 * (p - n)) / (p + n)) : null;
}
/** "+35%", "-4%", "0%", or "–" when not computable */
export function net(p: number, n: number): string {
  const v = netN(p, n);
  if (v === null) return "–";
  return (v > 0 ? "+" : "") + v + "%";
}
/** "12%" (rounded) or "–" when b is 0 */
export function pct(a: number, b: number): string {
  return b ? Math.round((100 * a) / b) + "%" : "–";
}
export type RowKey = keyof LensRow | ((r: LensRow) => string | string[] | undefined | null);

/** the list of non-empty string values a row has for a key (array keys give several) */
export function keys(r: LensRow, k: RowKey): string[] {
  const v = typeof k === "function" ? k(r) : (r[k] as unknown);
  const arr = Array.isArray(v) ? v : [v];
  return arr.filter((x) => x !== undefined && x !== null && x !== "" && x !== false).map((x) => String(x));
}
/** rows grouped by key; array-valued keys put the row in every group; empty values are skipped */
export function group(rows: LensRow[], key: RowKey): Map<string, LensRow[]> {
  const g = new Map<string, LensRow[]>();
  for (const r of rows) {
    for (const v of new Set(keys(r, key))) {
      const list = g.get(v);
      if (list) list.push(r);
      else g.set(v, [r]);
    }
  }
  return g;
}
/** groups sorted by size desc (ties: key asc); skip = keys to leave out */
export function ranked(rows: LensRow[], key: RowKey, skip: string[] = []): [string, LensRow[]][] {
  return [...group(rows, key)]
    .filter(([k]) => !skip.includes(k))
    .sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
}
export function sumReach(rows: LensRow[]): number {
  let t = 0;
  for (const r of rows) t += r.r || 0;
  return t;
}
export function sumInteractions(rows: LensRow[]): number {
  let t = 0;
  for (const r of rows) t += r.i || 0;
  return t;
}

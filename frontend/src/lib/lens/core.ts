import type { LensRow, Sentiment } from "./types";

// Building blocks ported from the VeraLab dashboard (sc, net, pct, group, ranked). IMPLEMENTED BY: lens-lib agent.

export const SENT: Sentiment[] = ["positive", "neutral", "negative"];
export const LBL: Record<Sentiment, string> = { positive: "Positivo", neutral: "Neutro", negative: "Negativo" };

/** counts per sentiment; rows with s === null are not counted */
export function sc(_rows: LensRow[]): Record<Sentiment, number> { throw new Error("not implemented"); }
/** net sentiment in points: round(100*(p-n)/(p+n)); null when p+n === 0 */
export function netN(_p: number, _n: number): number | null { throw new Error("not implemented"); }
/** "+35%", "-4%", "0%", or "–" when not computable */
export function net(_p: number, _n: number): string { throw new Error("not implemented"); }
/** "12%" (rounded) or "–" when b is 0 */
export function pct(_a: number, _b: number): string { throw new Error("not implemented"); }
export type RowKey = keyof LensRow | ((r: LensRow) => string | string[] | undefined | null);
/** rows grouped by key; array-valued keys put the row in every group; empty values are skipped */
export function group(_rows: LensRow[], _key: RowKey): Map<string, LensRow[]> { throw new Error("not implemented"); }
/** groups sorted by size desc (ties: key asc); skip = keys to leave out */
export function ranked(_rows: LensRow[], _key: RowKey, _skip?: string[]): [string, LensRow[]][] { throw new Error("not implemented"); }
export function sumReach(_rows: LensRow[]): number { throw new Error("not implemented"); }
export function sumInteractions(_rows: LensRow[]): number { throw new Error("not implemented"); }

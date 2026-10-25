import type { LensPayload, LensRow } from "./types";

// Global filters (VeraLab: Periodo, Dal, Al, 7/14/30/90 gg, Canale, Topic, Prodotto, Reset). IMPLEMENTED BY: lens-lib agent.

export interface LensFilters {
  /** "" = whole period | "2026-Q3" | "2026-09" | "custom" */
  period: string;
  from: string;
  to: string;
  channel: string;
  /** theme name or "" */
  theme: string;
  /** tracked-brand name or "" */
  brand: string;
}
export type Days = LensPayload["days"];
export interface PrevWindow { rows: LensRow[]; from: string; to: string; has: boolean }

export function defaultFilters(_days: Days): LensFilters { throw new Error("not implemented"); }
/** options for the Periodo select: "Tutto il periodo", "Trimestre 2026-Q3"…, "Mese 2026-09"…, "Personalizzato" (newest first) */
export function periodOptions(_rows: LensRow[]): { value: string; label: string }[] { throw new Error("not implemented"); }
/** [from,to] of a quarter ("2026-Q3") or month ("2026-09"); the whole data range for "" / "custom" */
export function rangeForPeriod(_period: string, _days: Days): [string, string] { throw new Error("not implemented"); }
/** last n days ending on the LAST day of the data (clamped to the first day) */
export function quickRange(_n: number, _days: Days): [string, string] { throw new Error("not implemented"); }
export function shiftDay(_d: string, _n: number): string { throw new Error("not implemented"); }
export function spanDays(_a: string, _b: string): number { throw new Error("not implemented"); }
/** rows inside [from,to] that match channel / theme / brand */
export function applyFilters(_rows: LensRow[], _f: LensFilters): LensRow[] { throw new Error("not implemented"); }
/** the window of equal length right before [from,to] with the same non-date filters; has=false when it starts before the first day of the data */
export function previousWindow(_rows: LensRow[], _f: LensFilters, _days: Days): PrevWindow { throw new Error("not implemented"); }

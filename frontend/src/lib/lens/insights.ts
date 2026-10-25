import type { LensParent, LensRow } from "./types";
import type { Days, LensFilters, PrevWindow } from "./filters";

// Automatic "Insight" sentences per section (VeraLab autoInsights), recomputed on every filter change. IMPLEMENTED BY: lens-lib agent.

export type InsightPart = string | { b: string };
export interface Insight {
  /** text parts; { b } is bold */
  parts: InsightPart[];
  /** rows behind the sentence: the UI shows "vedi post →" which opens the drawer with them */
  rows?: LensRow[];
  /** drawer title for those rows */
  title?: string;
}
export type InsightSection = "sintesi" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "impatto";

export function autoInsights(
  _rows: LensRow[], _prev: PrevWindow, _f: LensFilters, _days: Days, _parents: Record<string, LensParent>,
): Record<InsightSection, Insight[]> { throw new Error("not implemented"); }

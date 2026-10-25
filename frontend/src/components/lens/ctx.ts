import type { LensFilters, LensPayload, LensRow, PrevWindow } from "@/lib/lens";

export type LensSection = "sintesi" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "temi" | "impatto" | "traffico" | "report";

/** everything a section needs; built by LensWorkspace */
export interface SectionCtx {
  projectId: number;
  payload: LensPayload;
  /** rows after the global filters */
  rows: LensRow[];
  /** the equal-length window before the selected one (for the "vs periodo precedente" deltas) */
  prev: PrevWindow;
  filters: LensFilters;
  /** open the right-hand drawer with these rows */
  drill: (title: string, rows: LensRow[]) => void;
  /** jump to another page (e.g. "temi" to generate the themes, "dati" to import) */
  /** reload the compact rows without leaving the page (e.g. after the themes changed) */
  reload?: () => void;
  go: (target: LensSection | "dati" | "settings" | "brands" | "collegamenti") => void;
}

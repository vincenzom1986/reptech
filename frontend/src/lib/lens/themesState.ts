import { formatInt } from "@/lib/formatNumber";
import type { LensFilters } from "./filters";

export const LENS_REBUILD_POLL_MS = 5000;
export const LENS_REBUILD_MAX_MS = 10 * 60 * 1000;

/** A Tema filter naming a theme that no longer exists (renamed/removed by hand) must be cleared.
 *  Never while the server is still applying the themes: the list can be momentarily empty. */
export function staleThemeFilter(filters: Pick<LensFilters, "theme">, themes: string[], rebuilding: boolean): boolean {
  return !rebuilding && !!filters.theme && !themes.includes(filters.theme);
}

/** Should the rows be fetched again? Yes every 5 s while the server says the themes are being applied, for at most 10 minutes. */
export function lensRebuildDecision(rebuilding: boolean, elapsedMs: number): { poll: boolean; delayMs: number } {
  return { poll: rebuilding && elapsedMs < LENS_REBUILD_MAX_MS, delayMs: LENS_REBUILD_POLL_MS };
}

/** Sentence of the «senza tema» banner; while rebuilding the percentage would be misleading (every row looks untagged). */
export function untaggedNoticeText(rebuilding: boolean, pct: number, count: number): string {
  if (rebuilding) return "Sto applicando i temi alle mention…";
  return `Il ${pct}% delle mention (${formatInt(count)}) non ha nessun tema. Se hai importato dati nuovi, aggiorna i temi.`;
}

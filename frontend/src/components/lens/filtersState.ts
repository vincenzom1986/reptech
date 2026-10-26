import { formatDay } from "@/lib/dateIt";
import { formatInt } from "@/lib/formatNumber";
import { applyFilters, previousWindow, quickRange, spanDays } from "@/lib/lens";
import type { ContentFilter, Days, LensFilters, LensRow, PrevWindow } from "@/lib/lens";
import type { PageTabs } from "@/lib/nav";
import type { LensSection } from "./ctx";

/** the «Temi» tab of Temi e brand is about the themes themselves: no Tema filter and no "senza tema" tag there (the «Nel tempo e brand» tab has both) */
export const onThemesTab = (section: LensSection, tabs: PageTabs): boolean => section === "temi" && tabs.temi === "temi";

/** the filters that actually apply: where the Tema select is hidden (Temi tab) a Tema picked elsewhere is ignored */
export const effectiveFilters = (filters: LensFilters, hideTheme: boolean): LensFilters => (hideTheme ? { ...filters, theme: "" } : filters);

/** Rows counted by the «N mention con data» line: on the Temi tab the Tema select is hidden, so a Tema picked elsewhere must not count. */
export function counterRows(all: LensRow[], filters: LensFilters, hideTheme: boolean, ownAccounts: readonly string[] = []): LensRow[] {
  return applyFilters(all, effectiveFilters(filters, hideTheme), ownAccounts);
}

/** Usage: const { filters, rows, prev } = sectionData(payload.rows, filters, payload.days, onThemesTab(section, tabs)).
 *  What a section receives: the same rule as the counter (counterRows), so the Temi tab never depends on a hidden Tema. */
export function sectionData(all: LensRow[], filters: LensFilters, days: Days, hideTheme: boolean, ownAccounts: readonly string[] = []): { filters: LensFilters; rows: LensRow[]; prev: PrevWindow } {
  const f = effectiveFilters(filters, hideTheme);
  return { filters: f, rows: counterRows(all, filters, hideTheme, ownAccounts), prev: previousWindow(all, f, days, ownAccounts) };
}

/** A «Account del post» naming an owner no longer in the list (data reloaded) must be cleared; same for «Escludi i miei account» without accounts. */
export function staleThreadFilters(filters: LensFilters, owners: { k: string }[], ownAccounts: string[]): Partial<Pick<LensFilters, "owner" | "excludeOwn">> | null {
  const out: Partial<Pick<LensFilters, "owner" | "excludeOwn">> = {};
  if (filters.owner && !owners.some((o) => o.k === filters.owner)) out.owner = "";
  if (filters.excludeOwn && ownAccounts.length === 0) out.excludeOwn = false;
  return Object.keys(out).length ? out : null;
}

// Pure state transitions of the filter bar. Date ranges are computed by the caller (rangeForPeriod / quickRange)
// and passed in the action, so this file has no dependency on the data.
export type FilterAction =
  | { type: "period"; period: string; range: [string, string] }
  | { type: "quick"; range: [string, string] }
  | { type: "from"; value: string }
  | { type: "to"; value: string }
  | { type: "channel" | "theme" | "brand" | "owner"; value: string }
  | { type: "content"; value: ContentFilter }
  | { type: "excludeOwn"; value: boolean }
  | { type: "reset"; filters: LensFilters };

function ordered(from: string, to: string): [string, string] {
  return from && to && from > to ? [to, from] : [from, to];
}

export function filtersReducer(state: LensFilters, a: FilterAction): LensFilters {
  switch (a.type) {
    case "period": {
      if (a.period === "custom") return { ...state, period: "custom" };
      return { ...state, period: a.period, from: a.range[0], to: a.range[1] };
    }
    case "quick":
      return { ...state, period: "custom", from: a.range[0], to: a.range[1] };
    case "from": {
      const [from, to] = ordered(a.value, state.to);
      return { ...state, period: "custom", from, to };
    }
    case "to": {
      const [from, to] = ordered(state.from, a.value);
      return { ...state, period: "custom", from, to };
    }
    case "channel": return { ...state, channel: a.value };
    case "theme": return { ...state, theme: a.value };
    case "brand": return { ...state, brand: a.value };
    case "content": return { ...state, content: a.value };
    case "owner": return { ...state, owner: a.value };
    case "excludeOwn": return { ...state, excludeOwn: a.value };
    case "reset": return a.filters;
  }
}

export type QuickChoice = 7 | 14 | 30 | 90 | "all" | "custom";

/** Which quick button matches the current range: "all" (whole data, no period picked), 7/14/30/90, or "custom". */
export function activeQuick(f: LensFilters, days: Days): QuickChoice {
  if (!days) return "custom";
  if (f.period === "" && f.from === days.first && f.to === days.last) return "all";
  if (f.period === "" || f.period === "custom") {
    for (const n of [7, 14, 30, 90] as const) {
      const [from, to] = quickRange(n, days);
      if (f.from === from && f.to === to) return n;
    }
    if (f.from === days.first && f.to === days.last) return "all";
  }
  return "custom";
}

/** Note shown when a quick preset (7/14/30/90 gg) reaches back before the first day of the data (the range is the whole dataset). */
export function datasetStartNote(f: LensFilters, days: Days): string | null {
  if (!days) return null;
  const a = activeQuick(f, days);
  if (typeof a === "number" && spanDays(days.first, days.last) < a) return `Dati disponibili dal ${formatDay(days.first)}: questo periodo li mostra tutti`;
  return null;
}

/** «N su T mention» only when the filters narrow the data down; null when all dated mentions are shown (nothing to say). */
export function counterText(shown: number, total: number): string | null {
  return shown === total ? null : `${formatInt(shown)} su ${formatInt(total)} mention`;
}

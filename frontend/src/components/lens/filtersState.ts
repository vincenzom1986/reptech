import { formatDay } from "@/lib/dateIt";
import { applyFilters, quickRange, spanDays } from "@/lib/lens";
import type { Days, LensFilters, LensRow } from "@/lib/lens";

/** Rows counted by the «N mention con data» line: on the Temi page the Tema select is hidden, so a Tema picked elsewhere must not count. */
export function counterRows(all: LensRow[], filters: LensFilters, hideTheme: boolean): LensRow[] {
  return applyFilters(all, hideTheme ? { ...filters, theme: "" } : filters);
}

// Pure state transitions of the filter bar. Date ranges are computed by the caller (rangeForPeriod / quickRange)
// and passed in the action, so this file has no dependency on the data.
export type FilterAction =
  | { type: "period"; period: string; range: [string, string] }
  | { type: "quick"; range: [string, string] }
  | { type: "from"; value: string }
  | { type: "to"; value: string }
  | { type: "channel" | "theme" | "brand"; value: string }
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

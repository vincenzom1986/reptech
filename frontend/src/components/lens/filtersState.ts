import type { LensFilters } from "@/lib/lens";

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

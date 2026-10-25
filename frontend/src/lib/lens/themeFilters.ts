import type { AnalyticsFilters } from "@/api";
import type { LensFilters } from "./filters";

/** The shared lens filters in the shape the Temi endpoints expect (empty values are left out). */
export function toAnalyticsFilters(f: LensFilters): AnalyticsFilters {
  const out: AnalyticsFilters = {};
  if (f.from) out.from = f.from;
  if (f.to) out.to = f.to;
  if (f.channel) out.channel = f.channel;
  if (f.brand) out.brand = f.brand;
  return out;
}

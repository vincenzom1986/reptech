import type { LensRow } from "@/lib/lens/types";

export type BrandsCardState = "none" | "nomatch" | "ready";

/** none: no tracked brand; nomatch: brands exist but no non-spam, non-duplicate post matches any of them; ready otherwise. */
export function brandsCardState(brandNames: string[], allRows: LensRow[]): BrandsCardState {
  if (brandNames.length === 0) return "none";
  return allRows.some((r) => r.pr.length > 0) ? "ready" : "nomatch";
}

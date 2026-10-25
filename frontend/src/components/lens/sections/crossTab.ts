import { ranked } from "@/lib/lens/core";
import type { RowKey } from "@/lib/lens/core";
import type { LensRow } from "@/lib/lens/types";

export interface CrossTab {
  /** row labels, ranked by total mentions (descending) */
  labels: string[];
  months: string[];
  /** cells[labelIndex][monthIndex] = rows of that label in that month */
  cells: LensRow[][][];
}

/** Rows = top `topN` groups of `key`, columns = months ("YYYY-MM"). A mention with several keys counts in each. */
export function crossTab(rows: LensRow[], key: RowKey, months: string[], topN = 15): CrossTab {
  const top = ranked(rows, key).slice(0, topN);
  const cells = top.map(([, rs]) => {
    const byM = new Map<string, LensRow[]>();
    for (const r of rs) {
      if (!r.d) continue;
      const m = r.d.slice(0, 7);
      const l = byM.get(m);
      if (l) l.push(r);
      else byM.set(m, [r]);
    }
    return months.map((m) => byM.get(m) ?? []);
  });
  return { labels: top.map(([k]) => k), months, cells };
}

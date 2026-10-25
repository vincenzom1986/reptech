import { AnalyticsFilters } from "@/api";

import { formatDay } from "@/lib/dateIt";

const itDate = formatDay;

// The saved management summary remembers the filters it was generated with: say which period it covers.
export function describeScope(f: AnalyticsFilters | null | undefined): string {
  const parts: string[] = [];
  if (f?.from && f?.to) parts.push(`dal ${itDate(f.from)} al ${itDate(f.to)}`);
  else if (f?.from) parts.push(`dal ${itDate(f.from)}`);
  else if (f?.to) parts.push(`fino al ${itDate(f.to)}`);
  if (f?.channel) parts.push(`canale ${f.channel}`);
  if (f?.brand) parts.push(`brand ${f.brand}`);
  return parts.length ? parts.join(" · ") : "tutto il periodo dei dati";
}

export function sameScope(a: AnalyticsFilters | null | undefined, b: AnalyticsFilters | null | undefined): boolean {
  const key = (f: AnalyticsFilters | null | undefined) =>
    [f?.from || "", f?.to || "", f?.channel || "", f?.brand || ""].join("|");
  return key(a) === key(b);
}

// A period that spans the whole data set is the same scope as no period at all: the workspace always sends an
// explicit from/to for «Tutto», while a summary saved without a period has none.
function withoutWholeRange(f: AnalyticsFilters | null | undefined, range?: { first: string; last: string }): AnalyticsFilters | null | undefined {
  if (!f || !range || f.from !== range.first || f.to !== range.last) return f;
  return { ...f, from: undefined, to: undefined };
}

// Warning shown when the saved summary was made for filters other than the active ones; null when they match.
// `dataRange` (first/last day of the data) lets «Tutto» match a summary saved without a period.
export function staleNotice(
  saved: AnalyticsFilters | null | undefined,
  active: AnalyticsFilters | null | undefined,
  dataRange?: { first: string; last: string },
): string | null {
  const s = withoutWholeRange(saved, dataRange);
  if (sameScope(s, withoutWholeRange(active, dataRange))) return null;
  return `Generata per un altro periodo (${describeScope(s)}): premi Rigenera per aggiornarla`;
}

// Header line of the saved summary: when it was generated and for which scope.
export function generatedLabel(createdAt: string | null | undefined, saved: AnalyticsFilters | null | undefined): string {
  const day = createdAt ? formatDay(createdAt) : "";
  return day ? `Generata il ${day} · ${describeScope(saved)}` : `Generata per: ${describeScope(saved)}`;
}

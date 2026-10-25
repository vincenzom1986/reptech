import { AnalyticsFilters } from "@/api";

const itDate = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");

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

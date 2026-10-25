const LOCALE = "it-IT";

// "always": the Italian locale skips the separator on four-digit numbers (3703), which made 3703 and 13.724 look
// inconsistent side by side.
export function formatInt(n: number): string {
  return Math.round(n).toLocaleString(LOCALE, { useGrouping: "always" } as unknown as Intl.NumberFormatOptions);
}

export function formatDecimal(n: number, digits = 1): string {
  return n.toLocaleString(LOCALE, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function formatIndex(v: number): string {
  return formatDecimal(v, 1);
}

export function formatPct(part: number, total: number): string {
  if (total <= 0) return "0,0%";
  return `${formatDecimal((part / total) * 100, 1)}%`;
}

// Only for headline KPI tiles: large counts read better compact.
export function formatKpi(n: number): string {
  const abs = Math.abs(n);
  if (abs >= 1_000_000) return `${formatDecimal(n / 1_000_000, 1)} M`;
  if (abs >= 10_000) return `${formatDecimal(n / 1_000, 1)} K`;
  return formatInt(n);
}

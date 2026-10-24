import { DroppedKeyword, ThemeOverlap, ThemesSummary } from "@/api";
import { formatDecimal, formatInt } from "@/lib/formatNumber";

export const ASSIGNMENT_RULE =
  "Una menzione appartiene a un tema se contiene una sua parola chiave intera (maiuscole e minuscole non contano). " +
  "Può appartenere a più temi; se non ne contiene nessuna resta non classificata.";

export function summaryText(s: ThemesSummary): string {
  const n = s.themes_with_posts;
  const cover = n === 1
    ? `1 tema copre il ${formatDecimal(s.covered_pct)}% delle menzioni`
    : `${formatInt(n)} temi coprono il ${formatDecimal(s.covered_pct)}% delle menzioni`;
  return `${cover} · ${formatDecimal(s.unclassified_pct)}% non classificate · ${formatDecimal(s.multi_pct)}% delle classificate è in più di un tema`;
}

export function shareText(shareOfTotal: number | undefined): string | null {
  if (shareOfTotal === undefined) return null;
  return `${formatDecimal(shareOfTotal * 100)}% delle menzioni`;
}

export function overlapText(o: ThemeOverlap | undefined): string | null {
  if (!o) return null;
  if (o.multi === 0) return "Nessuna menzione condivisa con altri temi";
  const who = o.with.map((w) => `${w.name} (${formatInt(w.count)})`).join(", ");
  return `Il ${formatDecimal(o.multi_pct)}% delle sue menzioni è anche in: ${who}`;
}

const REASONS: Record<string, string> = {
  generic: "troppo generica (compare in oltre metà dei testi)",
  brand: "è un brand tracciato",
  too_short: "troppo corta",
};

export function droppedText(d: DroppedKeyword, themeName: (id: string) => string): string {
  return `«${d.keyword}» in ${themeName(d.theme)}: ${REASONS[d.reason] ?? d.reason}`;
}

export function visibleKeywords(keywords: string[] | undefined, max = 8): { shown: string[]; hidden: number } {
  const all = keywords ?? [];
  return { shown: all.slice(0, max), hidden: Math.max(0, all.length - max) };
}

export function compactText(text: string, max = 160): string {
  const t = text.replace(/\s+/g, " ").trim();
  return t.length <= max ? t : `${t.slice(0, max).trimEnd()}…`;
}

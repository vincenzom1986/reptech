import { AnalyticsFilters } from "@/api";

import { formatDay } from "@/lib/dateIt";
import { formatInt } from "@/lib/formatNumber";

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
export function generatedLabel(createdAt: string | null | undefined, saved: AnalyticsFilters | null | undefined, mentions?: number | null): string {
  const day = createdAt ? formatDay(createdAt) : "";
  const on = typeof mentions === "number" ? ` · su ${formatInt(mentions)} mention` : "";
  return day ? `Generata il ${day} · ${describeScope(saved)}${on}` : `Generata per: ${describeScope(saved)}${on}`;
}

// Warning when the data changed after the summary was generated (new import, recomputed dates...); null when
// it is still up to date. `saved` is null for summaries saved before the count was recorded: say so honestly.
export function dataChangedNotice(saved: number | null | undefined, now: number | null | undefined): string | null {
  if (now === null || now === undefined) return null;
  if (saved === null || saved === undefined) {
    return "Generata prima che registrassimo su quante mention: non posso dirti se è aggiornata. Premi Rigenera per essere sicuro.";
  }
  if (saved === now) return null;
  return `Generata su ${formatInt(saved)} mention, oggi sono ${formatInt(now)}: premi Rigenera per aggiornarla.`;
}

/** a server timestamp ("2026-10-24T09:30:00", naive = UTC) as milliseconds; NaN when invalid */
function stamp(iso: string | null | undefined): number {
  const t = (iso ?? "").trim();
  if (!t) return NaN;
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/i.test(t) || !t.includes("T") ? t : `${t}Z`).getTime();
}

export interface OutdatedInput {
  /** when the summary was generated (server timestamp) */
  createdAt: string | null | undefined;
  /** mentions it was generated on (absent for summaries saved before the count was recorded) */
  mentionsSaved?: number | null;
  /** mentions that match the same filters today */
  mentionsNow?: number | null;
  /** last publication day of the data (ISO day, from the lens payload) */
  dataLast?: string | null;
  /** most recent import of the project (server timestamp of the newest dataset) */
  lastImport?: string | null;
}

/** Usage: isOutdated({ createdAt, mentionsSaved, mentionsNow, dataLast, lastImport }) → true when the data changed
 *  after the summary was generated: a different mention count, data published on a later day than the generation
 *  day, or an import after the generation. Without a generation date nothing can be said (false). */
export function isOutdated(x: OutdatedInput): boolean {
  if (!x.createdAt) return false;
  const counted = typeof x.mentionsSaved === "number" && typeof x.mentionsNow === "number";
  if (counted && x.mentionsSaved !== x.mentionsNow) return true;
  const day = x.createdAt.slice(0, 10);
  if (x.dataLast && /^\d{4}-\d{2}-\d{2}/.test(x.dataLast) && x.dataLast.slice(0, 10) > day) return true;
  const gen = stamp(x.createdAt);
  const imp = stamp(x.lastImport);
  return !Number.isNaN(gen) && !Number.isNaN(imp) && imp > gen;
}

/** Usage: outdatedNotice({...}) → the strong warning of an old summary (text kept, but dimmed), or null when the
 *  summary is not known to be older than the data. Mentions the count when both numbers are known. */
export function outdatedNotice(x: OutdatedInput): string | null {
  if (!isOutdated(x)) return null;
  const until = x.dataLast && formatDay(x.dataLast) ? ` (fino al ${formatDay(x.dataLast)})` : "";
  const counted = typeof x.mentionsSaved === "number" && typeof x.mentionsNow === "number" && x.mentionsSaved !== x.mentionsNow
    ? ` Era su ${formatInt(x.mentionsSaved)} mention, oggi sono ${formatInt(x.mentionsNow)}.` : "";
  return `Questa analisi è vecchia: è stata generata il ${formatDay(x.createdAt as string)}, i dati sono stati aggiornati dopo${until}.${counted}`
    + " I numeri nel testo possono non corrispondere a quelli sopra. Rigenera per allinearla.";
}

/** Usage: latestImport(datasets) → created_at of the newest dataset, or null when there are none */
export function latestImport(datasets: { created_at: string }[] | null | undefined): string | null {
  let best: string | null = null;
  let bestT = -Infinity;
  for (const d of datasets ?? []) {
    const t = stamp(d.created_at);
    if (!Number.isNaN(t) && t > bestT) { bestT = t; best = d.created_at; }
  }
  return best;
}

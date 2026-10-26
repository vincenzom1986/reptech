import { formatMonthIt } from "../dateIt";
import type { LensPayload, LensRow } from "./types";

// Global filters (VeraLab: Periodo, Dal, Al, 7/14/30/90 gg, Canale, Tema, Prodotto, Reset). All date math is UTC.

export interface LensFilters {
  /** "" = whole period | "2026-Q3" | "2026-09" | "custom" */
  period: string;
  from: string;
  to: string;
  channel: string;
  /** theme name or "" */
  theme: string;
  /** tracked-brand name or "" */
  brand: string;
  /** "" = everything | "posts" = only posts (!reply) | "comments" = only replies; absent = "" */
  content?: ContentFilter;
  /** thread owner key (LensRow.ow, one of payload.owners[].k) or ""; absent = "" */
  owner?: string;
  /** hide what the brand's own accounts write (their posts and their replies); customers' comments under them stay */
  excludeOwn?: boolean;
}
export type ContentFilter = "" | "posts" | "comments";
export type Days = LensPayload["days"];
export interface PrevWindow { rows: LensRow[]; from: string; to: string; has: boolean }

export function defaultFilters(days: Days): LensFilters {
  return { period: "", from: days?.first ?? "", to: days?.last ?? "", channel: "", theme: "", brand: "", content: "", owner: "", excludeOwn: false };
}

/** options for the Periodo select: "Tutto il periodo", "Trimestre 2026-Q3"…, "Mese 2026-09"…, "Personalizzato" (newest first) */
export function periodOptions(rows: LensRow[]): { value: string; label: string }[] {
  const months = new Set<string>();
  const quarters = new Set<string>();
  for (const r of rows) {
    if (!r.d) continue;
    const m = r.d.slice(0, 7);
    months.add(m);
    quarters.add(`${m.slice(0, 4)}-Q${Math.ceil(Number(m.slice(5, 7)) / 3)}`);
  }
  const desc = (s: Set<string>) => [...s].sort().reverse();
  return [
    { value: "", label: "Tutto il periodo" },
    ...desc(quarters).map((q) => ({ value: q, label: `${q.slice(6)}° trimestre ${q.slice(0, 4)}` })),
    ...desc(months).map((m) => ({ value: m, label: formatMonthIt(m) })),
    { value: "custom", label: "Personalizzato" },
  ];
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** [from,to] of a quarter ("2026-Q3") or month ("2026-09"); the whole data range for "" / "custom" */
export function rangeForPeriod(period: string, days: Days): [string, string] {
  const q = /^(\d{4})-Q([1-4])$/.exec(period);
  if (q) {
    const y = Number(q[1]);
    const n = Number(q[2]);
    return [iso(new Date(Date.UTC(y, 3 * n - 3, 1))), iso(new Date(Date.UTC(y, 3 * n, 0)))];
  }
  const m = /^(\d{4})-(\d{2})$/.exec(period);
  if (m) {
    const y = Number(m[1]);
    const mo = Number(m[2]);
    return [`${m[1]}-${m[2]}-01`, iso(new Date(Date.UTC(y, mo, 0)))];
  }
  return [days?.first ?? "", days?.last ?? ""];
}

export function shiftDay(d: string, n: number): string {
  const t = new Date(d + "T00:00:00Z");
  t.setUTCDate(t.getUTCDate() + n);
  return iso(t);
}
/** inclusive number of days between two ISO days */
export function spanDays(a: string, b: string): number {
  return Math.round((Date.parse(b + "T00:00:00Z") - Date.parse(a + "T00:00:00Z")) / 864e5) + 1;
}

/** last n days ending on the LAST day of the data (clamped to the first day) */
export function quickRange(n: number, days: Days): [string, string] {
  if (!days) return ["", ""];
  const from = shiftDay(days.last, -(n - 1));
  return [from < days.first ? days.first : from, days.last];
}

/** true when the row was written by one of the brand's own accounts: a post or a reply by them (customers' comments under their posts are not) */
export function writtenByOwn(r: LensRow, own: ReadonlySet<string>): boolean {
  if (own.size === 0) return false;
  if (r.ak && own.has(r.ak)) return true;
  // a post's owner is its author: covers a post whose author key is missing but whose owner is known
  return !r.reply && !!r.ow && own.has(r.ow);
}

type Matcher = (r: LensRow) => boolean;

function matcher(f: LensFilters, ownAccounts: readonly string[]): Matcher {
  const own = new Set(f.excludeOwn ? ownAccounts : []);
  const content = f.content ?? "";
  const owner = f.owner ?? "";
  return (r) =>
    (!f.channel || r.p === f.channel) && (!f.theme || r.t.includes(f.theme)) && (!f.brand || r.pr.includes(f.brand))
    && (content === "" || (content === "comments" ? r.reply : !r.reply))
    && (!owner || r.ow === owner)
    && !writtenByOwn(r, own);
}

/** rows inside [from,to] that match channel / theme / brand / content / post owner / own accounts.
 *  `ownAccounts` = payload.own_accounts (used only when f.excludeOwn). */
export function applyFilters(rows: LensRow[], f: LensFilters, ownAccounts: readonly string[] = []): LensRow[] {
  const m = matcher(f, ownAccounts);
  return rows.filter((r) => (!f.from || r.d >= f.from) && (!f.to || r.d <= f.to) && m(r));
}

/** the window of equal length right before [from,to] with the same non-date filters; has=false when it starts before the first day of the data */
export function previousWindow(rows: LensRow[], f: LensFilters, days: Days, ownAccounts: readonly string[] = []): PrevWindow {
  const n = spanDays(f.from, f.to);
  const from = shiftDay(f.from, -n);
  const to = shiftDay(f.from, -1);
  const m = matcher(f, ownAccounts);
  return {
    rows: rows.filter((r) => r.d >= from && r.d <= to && m(r)),
    from,
    to,
    has: !!days && from >= days.first,
  };
}

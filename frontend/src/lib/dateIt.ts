// Italian date helpers. All dates are ISO days ("AAAA-MM-GG"); computations use UTC so the day never shifts.
const DOW = ["dom", "lun", "mar", "mer", "gio", "ven", "sab"];
const MON = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
const MONTH_LONG = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

function parts(iso: string): [number, number, number] | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
}

export function formatDay(iso: string): string {
  const p = parts(iso);
  return p ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "";
}

export function formatDayShort(iso: string): string {
  const p = parts(iso);
  if (!p) return "";
  const dow = new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay();
  return `${DOW[dow]} ${p[2]} ${MON[p[1] - 1]}`;
}

export function formatRangeIt(from: string, to: string): string {
  const a = parts(from), b = parts(to);
  if (!a || !b) return [formatDay(from), formatDay(to)].filter(Boolean).join(" - ");
  if (a[0] !== b[0]) return `${formatDay(from)} - ${formatDay(to)}`;
  if (a[1] === b[1]) {
    return a[2] === b[2] ? `${a[2]} ${MONTH_LONG[a[1] - 1]} ${a[0]}` : `${a[2]}-${b[2]} ${MONTH_LONG[a[1] - 1]} ${a[0]}`;
  }
  return `${a[2]} ${MON[a[1] - 1]} - ${b[2]} ${MON[b[1] - 1]} ${a[0]}`;
}

export function parseDayIt(text: string): string | null {
  const m = /^\s*(\d{1,2})\/(\d{1,2})\/(\d{4})\s*$/.exec(text ?? "");
  if (!m) return null;
  const d = Number(m[1]), mo = Number(m[2]), y = Number(m[3]);
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
  return `${String(y).padStart(4, "0")}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

/** "2026-10" -> "ottobre 2026"; invalid input is returned unchanged. */
export function formatMonthIt(key: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(key ?? "");
  return m && Number(m[2]) >= 1 && Number(m[2]) <= 12 ? `${MONTH_LONG[Number(m[2]) - 1]} ${m[1]}` : key;
}

/** "2026-10" -> "ott 2026"; invalid input is returned unchanged. */
export function formatMonthShortIt(key: string): string {
  const m = /^(\d{4})-(\d{2})$/.exec(key ?? "");
  return m && Number(m[2]) >= 1 && Number(m[2]) <= 12 ? `${MON[Number(m[2]) - 1]} ${m[1]}` : key;
}

/** "2026-10-01" -> "01/10" */
export function formatDayMonth(iso: string): string {
  return parts(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}` : "";
}

/** Decide what to do with the text typed in a date field: valid -> new ISO day; empty -> unchanged, no error
 *  (with `allowEmpty`, for optional fields: empty clears the date); otherwise invalid. */
export function resolveDateInput(text: string, current: string, allowEmpty = false): { iso: string; invalid: boolean } {
  const iso = parseDayIt(text);
  if (iso) return { iso, invalid: false };
  if ((text ?? "").trim() === "" && (current === "" || allowEmpty)) return { iso: "", invalid: false };
  return { iso: current, invalid: true };
}

/**
 * Date and time of a server timestamp as "gg/mm/aaaa hh:mm" in the browser's local time.
 * The server sends naive ISO strings in UTC ("2026-10-26T09:12:03.123"): without a zone they are read as UTC, never as local.
 * `timeZone` is for tests (default = the browser's zone). Invalid input -> "".
 */
export function formatDateTimeIt(iso: string | null | undefined, timeZone?: string): string {
  const t = (iso ?? "").trim();
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(t)) return "";
  const withZone = /(Z|[+-]\d{2}:?\d{2})$/i.test(t) ? t : `${t}Z`;
  const d = new Date(withZone);
  if (Number.isNaN(d.getTime())) return "";
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("it-IT", { timeZone, day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
      .formatToParts(d).map((x) => [x.type, x.value]),
  );
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`;
}

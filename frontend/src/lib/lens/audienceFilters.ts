import type { AnalyticsFilters } from "@/api";
import type { Days, LensFilters } from "./filters";

/** lens label of a mention with an empty channel (backend app/metrics/lens.py UNKNOWN_CHANNEL) */
const UNKNOWN_CHANNEL = "(sconosciuto)";

/** Result of translating the workspace filters for GET /analytics/audience. */
export interface AudienceFilterTranslation {
  filters: AnalyticsFilters;
  /** labels (as in the filters bar) of the active filters the endpoint cannot apply */
  ignored: string[];
}

/**
 * Translate the lens filters into the filters of GET /projects/{id}/analytics/audience.
 * The endpoint supports period, channel and tracked brand; spam/duplicates are excluded by default on both sides.
 * Theme, content (posts/comments), post owner and "exclude own accounts" are computed in the browser only:
 * they are returned in `ignored` so the card can say so.
 * When the period is the whole data range, from/to are left out: same rows, and the server's warmed cache is hit.
 */
export function audienceFiltersFromLens(f: LensFilters, days: Days): AudienceFilterTranslation {
  const filters: AnalyticsFilters = {};
  const ignored: string[] = [];
  const whole = !!days && f.from === days.first && f.to === days.last;
  if (!whole) {
    if (f.from) filters.from = f.from;
    if (f.to) filters.to = f.to;
  }
  if (f.channel) {
    // "(sconosciuto)" is the lens label for an empty channel: the server cannot filter on it
    if (f.channel === UNKNOWN_CHANNEL) ignored.push(`Canale «${UNKNOWN_CHANNEL}»`);
    else filters.channel = f.channel;
  }
  if (f.brand) filters.brand = f.brand;
  if (f.theme) ignored.push("Tema");
  if (f.content) ignored.push("Contenuto");
  if (f.owner) ignored.push("Account del post");
  if (f.excludeOwn) ignored.push("Escludi i nostri account");
  return { filters, ignored };
}

/** "Tema" → "Il filtro Tema non si applica…"; several → "I filtri Tema e Contenuto non si applicano…" */
export function ignoredFiltersNote(ignored: string[]): string | null {
  if (ignored.length === 0) return null;
  const list = ignored.length === 1 ? ignored[0] : `${ignored.slice(0, -1).join(", ")} e ${ignored[ignored.length - 1]}`;
  return ignored.length === 1
    ? `Il filtro ${list} non si applica a questa scheda: età e genere sono calcolati sulle mention del periodo, del canale e del prodotto scelti.`
    : `I filtri ${list} non si applicano a questa scheda: età e genere sono calcolati sulle mention del periodo, del canale e del prodotto scelti.`;
}

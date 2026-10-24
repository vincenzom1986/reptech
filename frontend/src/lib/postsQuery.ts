import type { AnalyticsFilters } from "@/api";

export const UNKNOWN_LABEL = "(sconosciuto)";

export type PostsSentiment = "pos" | "neu" | "neg";

export interface PostsFilter {
  channel?: string;
  author?: string;
  domain?: string;
  sentiment?: PostsSentiment;
  q?: string;
  order?: "date" | "interactions";
}

const SENTIMENT_LABEL: Record<PostsSentiment, string> = { pos: "positivo", neu: "neutro", neg: "negativo" };

/** Query string for GET /projects/{id}/mentions. Spam/duplicate flags are always explicit so
 *  the drawer total matches the number shown by the widget it was opened from. */
export function buildMentionsParams(
  filter: PostsFilter, globals: AnalyticsFilters, page: { limit: number; offset: number },
): URLSearchParams {
  const p = new URLSearchParams();
  p.set("limit", String(page.limit));
  p.set("offset", String(page.offset));
  if (globals.from) p.set("from", globals.from);
  if (globals.to) p.set("to", globals.to);
  if (globals.brand) p.set("brand", globals.brand);
  p.set("exclude_spam", String(globals.exclude_spam !== false));
  p.set("exclude_duplicates", String(globals.exclude_duplicates !== false));
  const channel = filter.channel ?? globals.channel;
  if (channel) p.set("channel", channel);
  if (filter.author) p.set("author", filter.author);
  if (filter.domain) p.set("domain", filter.domain);
  if (filter.sentiment) p.set("sentiment", filter.sentiment);
  if (filter.q && filter.q.trim()) p.set("q", filter.q.trim());
  if (filter.order && filter.order !== "date") p.set("order", filter.order);
  return p;
}

export function describePostsFilter(filter: PostsFilter): string {
  const parts: string[] = [];
  if (filter.channel) parts.push(filter.channel === UNKNOWN_LABEL ? "Canale non indicato" : `Canale ${filter.channel}`);
  if (filter.author) parts.push(`Autore ${filter.author === UNKNOWN_LABEL ? "non indicato" : filter.author}`);
  if (filter.domain) parts.push(`Dominio ${filter.domain}`);
  if (filter.sentiment) parts.push(`sentiment ${SENTIMENT_LABEL[filter.sentiment]}`);
  if (filter.q) parts.push(`Testo contiene «${filter.q}»`);
  if (filter.order === "interactions") parts.push("più interagiti");
  if (parts.length === 0) return "Tutti i post";
  // "sentiment ..." e "più interagiti" restano minuscoli dopo il primo elemento
  return parts.join(" · ");
}

export function isHttpUrl(url: string | null | undefined): boolean {
  return typeof url === "string" && /^https?:\/\//i.test(url);
}

export function interactionsOf(m: {
  likes?: number | null; comments?: number | null; shares?: number | null; engagement?: number | null;
}): number {
  const parts = [m.likes, m.comments, m.shares];
  if (parts.some((v) => v != null)) return parts.reduce<number>((s, v) => s + (v ?? 0), 0);
  return m.engagement ?? 0;
}

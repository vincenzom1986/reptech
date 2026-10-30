import { safeHttpUrl } from "@/lib/safeUrl";
import { formatInt } from "@/lib/formatNumber";
import type { LensPost, LensRow, Sentiment } from "@/lib/lens/types";

// Pure logic of the post drawer: sort/filter the compact rows, take the first LIMIT, search on hydrated posts.
export const DRAWER_LIMIT = 300;
export type DrawerSort = "i" | "r" | "d";
export type SentimentFilter = "" | Sentiment;

export interface DrawerSelection {
  /** sentiment-filtered rows, sorted */
  sorted: LensRow[];
  /** the first DRAWER_LIMIT of them: the ones that are hydrated and shown */
  top: LensRow[];
  counts: Record<Sentiment, number>;
}

export function countSentiments(rows: LensRow[]): Record<Sentiment, number> {
  const c: Record<Sentiment, number> = { positive: 0, neutral: 0, negative: 0 };
  for (const r of rows) if (r.s) c[r.s]++;
  return c;
}

export function sortRows(rows: LensRow[], sort: DrawerSort): LensRow[] {
  const out = rows.slice();
  if (sort === "d") out.sort((a, b) => b.d.localeCompare(a.d) || b.i - a.i || a.id - b.id);
  else if (sort === "r") out.sort((a, b) => b.r - a.r || b.i - a.i || a.id - b.id);
  else out.sort((a, b) => b.i - a.i || b.r - a.r || a.id - b.id);
  return out;
}

export function selectRows(rows: LensRow[], sentiment: SentimentFilter, sort: DrawerSort, limit = DRAWER_LIMIT): DrawerSelection {
  const filtered = sentiment ? rows.filter((r) => r.s === sentiment) : rows;
  const sorted = sortRows(filtered, sort);
  return { sorted, top: sorted.slice(0, limit), counts: countSentiments(filtered) };
}

/** client-side text search on hydrated posts (text + author) */
export function searchPosts(posts: LensPost[], q: string): LensPost[] {
  const needle = q.trim().toLowerCase();
  if (!needle) return posts;
  return posts.filter((p) => `${p.text} ${p.a}`.toLowerCase().includes(needle));
}

export function countLine(total: number, counts: Record<Sentiment, number>, limit = DRAWER_LIMIT): string {
  return `${formatInt(total)} mention · ${formatInt(counts.positive)} positivi · ${formatInt(counts.neutral)} neutri · ${formatInt(counts.negative)} negativi`
    + (total > limit ? ` · mostrati i primi ${limit}` : "");
}

/** note shown when a search is typed and the list is longer than the hydrated window */
export function searchNote(q: string, total: number, limit = DRAWER_LIMIT): string | null {
  return q.trim() && total > limit ? `La ricerca copre solo le prime ${limit} mention dell'ordinamento scelto.` : null;
}

const at = (h: string) => (h ? `@${h.replace(/^@+/, "")}` : "");

/** «commento di @anna sul post di @veralab» / «post di @veralab»; the link to the thread's post when there is one */
export function threadLine(p: Pick<LensPost, "a" | "reply" | "owner" | "parent" | "thread_url">): { text: string; postUrl: string | null } {
  const author = at(p.a) || "autore n.d.";
  if (!p.reply) return { text: `post di ${author}`, postUrl: null };
  const owner = at(p.owner || p.parent?.a || "");
  return {
    text: `commento di ${author} ${owner ? `sul post di ${owner}` : "su un post (proprietario non indicato)"}`,
    postUrl: safeHttpUrl(p.thread_url || p.parent?.u || ""),
  };
}


/** said after the name of a link that opens another site, so a screen reader user knows the page will change */
export const NEW_TAB = "si apre in una nuova scheda";

/** Usage: postLinkLabel({ a: "mario", p: "Instagram" }) → "Apri il post di @mario su Instagram (si apre in una nuova scheda)".
 *  Every card of the drawer has its own link: the name says whose post it is, not just "Apri il post". */
export function postLinkLabel(p: Pick<LensPost, "a" | "p">): string {
  const who = at(p.a) || "autore non indicato";
  return `Apri il post di ${who}${p.p ? ` su ${p.p}` : ""} (${NEW_TAB})`;
}

/** name of the link to the post a comment answers */
export function parentLinkLabel(p: Pick<LensPost, "a" | "owner" | "parent">): string {
  const owner = at(p.owner || p.parent?.a || "");
  return `Apri il post commentato da ${at(p.a) || "autore non indicato"}${owner ? `, di ${owner}` : ""} (${NEW_TAB})`;
}

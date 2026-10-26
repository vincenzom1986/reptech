// Contract shared by the backend (GET /projects/{id}/lens/rows) and the VeraLab-style sections.
// One compact row per mention; every section computes in the browser from these rows, like the VeraLab dashboard.

export type Sentiment = "positive" | "neutral" | "negative";

export interface LensRow {
  id: number;
  /** publication day, UTC, YYYY-MM-DD (rows without a date are not sent) */
  d: string;
  /** channel as stored ("(sconosciuto)" when empty) */
  p: string;
  /** sentiment bucket (>0.33 positive, <-0.33 negative, else neutral); null = the mention has no sentiment */
  s: Sentiment | null;
  /** theme names (the project's themes; a mention can have several) */
  t: string[];
  /** tracked-brand names that match the mention (config "tracked_brands"); the VeraLab "product" */
  pr: string[];
  /** author handle; "" when missing or a placeholder ("instagramuser", "anonymous"...) */
  a: string;
  /** author normalized (no "@", lower case) to compare with owners / own accounts; "" when unknown */
  ak: string;
  /** reach (0 when missing) */
  r: number;
  /** interactions: likes+comments+shares, or the aggregate engagement when the parts are missing */
  i: number;
  /** domain ("" when missing) */
  dom: string;
  /** true when the mention is a reply / comment (post_type "reply", or it has a parent or a thread id) */
  reply: boolean;
  /** parent post key (parent_external_id, else thread id) when it is a reply, else "" */
  tu: string;
  /** owner of the thread, normalized: the post author for a reply, the author itself for a post; "" when unknown */
  ow: string;
  /** true for news / blogs / forums / reviews channels (VeraLab "Media e news") */
  media: boolean;
  /** original post URL, http(s) only, else "" */
  u: string;
  /** true when the text contains a question mark (wave 2; absent in wave 1) */
  q?: boolean;
}

export interface LensParent {
  /** owner of the parent post (spelling of owners[].n), else the author of the post found */
  a: string;
  /** first 180 characters of the parent post text */
  x: string;
  /** url of the parent post (http/https) or "" */
  u: string;
}

export interface LensPayload {
  rows: LensRow[];
  /** first and last publication day among ALL rows of the project (before any filter); null when empty */
  days: { first: string; last: string } | null;
  /** number of mentions in the project after the spam/duplicate exclusion */
  total: number;
  /** valid mentions with no publication date: they cannot be placed on a day, so they are not in `rows` */
  undated: number;
  /** all theme names of the project (for the Tema filter); [] when the themes were not generated */
  themes: string[];
  /** the server is still assigning the themes to the mentions: `t` is empty on every row until it finishes */
  themes_rebuilding?: boolean;
  /** tracked-brand names (for the Prodotto filter); [] when none configured */
  brands: string[];
  /** distinct channels (for the Canale filter) */
  channels: string[];
  /** top parents (by reply count) keyed by LensRow.tu, for the "posts that generate most conversation" table */
  parents: Record<string, LensParent>;
  /** thread owners (max 40, by mention count): k = LensRow.ow, n = spelling to show, c = mentions with ow == k */
  owners: LensOwner[];
  /** the brand's own accounts (config "own_accounts"), normalized like LensRow.ak */
  own_accounts: string[];
}

export interface LensOwner { k: string; n: string; c: number }

/** A hydrated post for the right-hand drawer (POST /projects/{id}/lens/posts). */
export interface LensPost {
  id: number;
  d: string;
  p: string;
  a: string;
  s: Sentiment | null;
  /** sentiment as the raw number, for sorting ties */
  sv: number | null;
  themes: string[];
  brands: string[];
  /** up to 600 characters */
  text: string;
  reach: number;
  interactions: number;
  url: string;
  reply: boolean;
  /** the post this one replies to, when known */
  parent: { a: string; x: string; u: string } | null;
  /** owner of the thread as written in the data ("" for a post or when unknown) */
  owner: string;
  /** link of the thread's post (http/https) or "" */
  thread_url: string;
}

import type { LensPayload, LensPost } from "./types";

// Payloads cached by the server before the thread fields existed lack ak / ow / owners / own_accounts / owner / thread_url:
// fill them with the "unknown" values so that every consumer can rely on the contract. Mutates in place (the rows can be 77k).

type Loose<T> = { [K in keyof T]?: T[K] };

export function normalizeLensPayload(p: Loose<LensPayload>): LensPayload {
  const rows = Array.isArray(p.rows) ? p.rows : [];
  for (const r of rows as Loose<LensPayload["rows"][number]>[]) {
    if (typeof r.ak !== "string") r.ak = "";
    if (typeof r.ow !== "string") r.ow = "";
  }
  return {
    ...p,
    rows,
    parents: p.parents ?? {},
    owners: Array.isArray(p.owners) ? p.owners : [],
    own_accounts: Array.isArray(p.own_accounts) ? p.own_accounts : [],
  } as LensPayload;
}

export function normalizeLensPosts(posts: Loose<LensPost>[]): LensPost[] {
  return posts.map((p) => ({ ...p, owner: typeof p.owner === "string" ? p.owner : "", thread_url: typeof p.thread_url === "string" ? p.thread_url : "" }) as LensPost);
}

import { describe, expect, it } from "vitest";
import { applyFilters, defaultFilters, previousWindow, writtenByOwn } from "./filters";
import { normalizeLensPayload, normalizeLensPosts } from "./compat";
import { threadGroups, threads } from "./series";
import { row } from "./fixtures";

const days = { first: "2026-09-01", last: "2026-09-30" };
// VeraLab posts, a VeraLab reply, customers' comments under VeraLab and under another account
const vPost = row({ a: "VeraLab", ak: "veralab", ow: "veralab" });
const vReply = row({ a: "VeraLab", ak: "veralab", ow: "veralab", reply: true, tu: "P1" });
const cUnderV = row({ a: "anna", ak: "anna", ow: "veralab", reply: true, tu: "P1" });
const cUnderO = row({ a: "bob", ak: "bob", ow: "overskin", reply: true, tu: "P2" });
const oPost = row({ a: "overskin", ak: "overskin", ow: "overskin" });
const rows = [vPost, vReply, cUnderV, cUnderO, oPost];
const f = defaultFilters(days);

describe("thread filters", () => {
  it("defaults are inert", () => {
    expect(f).toMatchObject({ content: "", owner: "", excludeOwn: false });
    expect(applyFilters(rows, f, ["veralab"])).toHaveLength(5);
  });
  it("Contenuto: only posts / only comments", () => {
    expect(applyFilters(rows, { ...f, content: "posts" })).toEqual([vPost, oPost]);
    expect(applyFilters(rows, { ...f, content: "comments" })).toEqual([vReply, cUnderV, cUnderO]);
  });
  it("Account del post filters on the thread owner", () => {
    expect(applyFilters(rows, { ...f, owner: "veralab" })).toEqual([vPost, vReply, cUnderV]);
  });
  it("Solo commenti + Account del post veralab + Escludi i miei account = only the customers' comments under VeraLab", () => {
    expect(applyFilters(rows, { ...f, content: "comments", owner: "veralab" })).toEqual([vReply, cUnderV]);
    expect(applyFilters(rows, { ...f, content: "comments", owner: "veralab", excludeOwn: true }, ["veralab"])).toEqual([cUnderV]);
  });
  it("Escludi i miei account removes posts and replies written by them, keeps customers under their posts", () => {
    expect(applyFilters(rows, { ...f, excludeOwn: true }, ["veralab", "overskin"])).toEqual([cUnderV, cUnderO]);
    // without a list the switch does nothing
    expect(applyFilters(rows, { ...f, excludeOwn: true }, [])).toHaveLength(5);
  });
  it("a post with an unknown author key but an own owner is still the brand's post", () => {
    const p = row({ a: "", ak: "", ow: "veralab" });
    expect(writtenByOwn(p, new Set(["veralab"]))).toBe(true);
    expect(writtenByOwn({ ...p, reply: true }, new Set(["veralab"]))).toBe(false);
  });
  it("the previous window uses the same thread filters", () => {
    const old = [row({ d: "2026-08-20", reply: true, ow: "veralab", ak: "x" }), row({ d: "2026-08-21", ow: "veralab", ak: "veralab" })];
    const w = previousWindow(old, { ...f, from: "2026-09-01", to: "2026-09-30", content: "comments" }, { first: "2026-08-01", last: "2026-09-30" });
    expect(w.rows).toHaveLength(1);
  });
});

describe("threadGroups", () => {
  it("groups comments by post with owner (parents first, else the replies' owner), reach and total", () => {
    const rs = [cUnderV, vReply, { ...cUnderO, r: 7 }, row({ reply: true, tu: "P2", ow: "overskin", r: 3 })];
    const g = threadGroups(rs, { P1: { a: "VeraLab", x: "Il siero", u: "https://x.it/p1" } }, 1);
    expect(g.total).toBe(2);
    expect(g.list).toHaveLength(1);
    expect(g.list[0]).toMatchObject({ key: "P1", owner: "VeraLab" });
    const all = threadGroups(rs, {});
    expect(all.list.find((t) => t.key === "P2")).toMatchObject({ owner: "overskin", reach: 10 });
    expect(threads(rs, {}).length).toBe(2);
  });
});

describe("compat with cached payloads", () => {
  it("fills ak/ow/owners/own_accounts and owner/thread_url when missing", () => {
    const p = normalizeLensPayload({ rows: [{ id: 1 } as never], days: null, total: 1, undated: 0, themes: [], brands: [], channels: [] } as never);
    expect(p.rows[0]).toMatchObject({ ak: "", ow: "" });
    expect(p.owners).toEqual([]);
    expect(p.own_accounts).toEqual([]);
    expect(p.parents).toEqual({});
    expect(normalizeLensPosts([{ id: 1 } as never])[0]).toMatchObject({ owner: "", thread_url: "" });
  });
  it("keeps the values sent by the server", () => {
    const p = normalizeLensPayload({ rows: [row({ ak: "anna", ow: "veralab" })], owners: [{ k: "veralab", n: "VeraLab", c: 1 }], own_accounts: ["veralab"] } as never);
    expect(p.rows[0]).toMatchObject({ ak: "anna", ow: "veralab" });
    expect(p.own_accounts).toEqual(["veralab"]);
  });
});

describe("previous window · owner and own accounts", () => {
  const range = { first: "2026-08-01", last: "2026-09-30" };
  const old = [
    row({ d: "2026-08-20", ak: "veralab", ow: "veralab" }),                      // my post
    row({ d: "2026-08-21", ak: "anna", ow: "veralab", reply: true, tu: "P" }),  // customer under my post
    row({ d: "2026-08-22", ak: "bob", ow: "overskin", reply: true, tu: "Q" }),  // customer under another account
  ];
  const cur = { ...f, from: "2026-09-01", to: "2026-09-30" };
  it("respects «Account del post»", () => {
    expect(previousWindow(old, { ...cur, owner: "veralab" }, range).rows).toEqual([old[0], old[1]]);
  });
  it("respects «Escludi i miei account»", () => {
    expect(previousWindow(old, { ...cur, excludeOwn: true }, range, ["veralab"]).rows).toEqual([old[1], old[2]]);
    expect(previousWindow(old, { ...cur, owner: "veralab", excludeOwn: true }, range, ["veralab"]).rows).toEqual([old[1]]);
  });
});

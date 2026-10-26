import { describe, expect, it } from "vitest";
import { countLine, countSentiments, searchNote, searchPosts, selectRows, sortRows } from "./drawerLogic";
import type { LensPost, LensRow } from "@/lib/lens/types";

const row = (id: number, o: Partial<LensRow> = {}): LensRow => ({
  id, d: "2026-01-01", p: "X", s: "neutral", t: [], pr: [], a: "", ak: "", r: 0, i: 0, dom: "", reply: false, tu: "", ow: "", media: false, u: "", ...o,
});
const rows = [row(1, { i: 5, r: 10, s: "positive", d: "2026-01-03" }), row(2, { i: 9, r: 1, s: "negative", d: "2026-01-01" }), row(3, { i: 5, r: 50, s: "neutral", d: "2026-01-02" })];

describe("drawerLogic", () => {
  it("sorts by impact then reach", () => expect(sortRows(rows, "i").map((r) => r.id)).toEqual([2, 3, 1]));
  it("sorts by reach", () => expect(sortRows(rows, "r").map((r) => r.id)).toEqual([3, 1, 2]));
  it("sorts by date desc", () => expect(sortRows(rows, "d").map((r) => r.id)).toEqual([1, 3, 2]));
  it("does not mutate the input", () => { sortRows(rows, "r"); expect(rows[0].id).toBe(1); });
  it("filters by sentiment and limits", () => {
    const s = selectRows(rows, "negative", "i");
    expect(s.sorted.map((r) => r.id)).toEqual([2]);
    expect(selectRows(rows, "", "i", 2).top).toHaveLength(2);
  });
  it("counts ignore null sentiment", () => {
    expect(countSentiments([...rows, row(4, { s: null })])).toEqual({ positive: 1, neutral: 1, negative: 1 });
  });
  it("count line mentions the limit only when exceeded", () => {
    const c = { positive: 1, neutral: 2, negative: 3 };
    expect(countLine(6, c)).toBe("6 mention · 1 positivi · 2 neutri · 3 negativi");
    expect(countLine(301, c)).toContain("mostrati i primi 300");
  });
  it("search matches text and author, case-insensitive", () => {
    const posts = [{ id: 1, a: "Mario", text: "Ciao mondo" }, { id: 2, a: "luigi", text: "altro" }] as LensPost[];
    expect(searchPosts(posts, "MARIO")).toHaveLength(1);
    expect(searchPosts(posts, "ALTRO")).toHaveLength(1);
    expect(searchPosts(posts, " ")).toHaveLength(2);
  });
  it("search note only with a query and a long list", () => {
    expect(searchNote("a", 301)).toBe("La ricerca copre solo le prime 300 mention dell'ordinamento scelto.");
    expect(searchNote("", 301)).toBeNull();
    expect(searchNote("a", 10)).toBeNull();
  });
});

import { threadLine } from "./drawerLogic";

describe("threadLine", () => {
  const post = { a: "VeraLab", reply: false, owner: "", parent: null, thread_url: "" };
  it("a post says who wrote it", () => {
    expect(threadLine(post)).toEqual({ text: "post di @VeraLab", postUrl: null });
  });
  it("a comment says who wrote it and on whose post, with the post link (http/https only)", () => {
    expect(threadLine({ a: "anna", reply: true, owner: "veralab", parent: null, thread_url: "https://www.instagram.com/p/ABC/" }))
      .toEqual({ text: "commento di @anna sul post di @veralab", postUrl: "https://www.instagram.com/p/ABC/" });
    expect(threadLine({ a: "", reply: true, owner: "", parent: { a: "ente", x: "", u: "javascript:alert(1)" }, thread_url: "" }))
      .toEqual({ text: "commento di autore n.d. sul post di @ente", postUrl: null });
    expect(threadLine({ a: "anna", reply: true, owner: "", parent: null, thread_url: "" }).text).toBe("commento di @anna su un post (proprietario non indicato)");
  });
});

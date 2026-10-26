import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import type { LensParent, LensPayload, LensRow } from "@/lib/lens/types";
import { FIRST_TABS } from "@/lib/nav";
import type { SectionCtx } from "../ctx";
import { ConversazioniSection, NO_THREADS_TEXT } from "./ConversazioniSection";

const days = { first: "2026-09-01", last: "2026-09-30" };
function render(rows: LensRow[], parents: Record<string, LensParent> = {}): string {
  const payload: LensPayload = { rows, days, total: rows.length, undated: 0, themes: [], brands: [], channels: ["Instagram"], parents, owners: [], own_accounts: [] };
  const ctx: SectionCtx = { projectId: 1, payload, rows, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go: () => {},
    tabs: { ...FIRST_TABS, conversazioni: "risposte" }, setTab: () => {} };
  return renderToStaticMarkup(<ConversazioniSection {...ctx} />);
}

describe("Conversazioni · Risposte", () => {
  it("one row per post: owner, link, text, comments and sentiment counts, reach", () => {
    const rs = [
      row({ reply: true, tu: "P1", ow: "veralab", s: "negative", r: 10, a: "anna" }),
      row({ reply: true, tu: "P1", ow: "veralab", s: "positive", r: 5, a: "bob" }),
      row({ reply: true, tu: "P2", ow: "overskin", s: "neutral" }),
    ];
    const h = render(rs, { P1: { a: "VeraLab", x: "Il nuovo siero è arrivato", u: "https://www.instagram.com/p/ABC/" } });
    expect(h).toContain("Post di @VeraLab");
    expect(h).toContain("Il nuovo siero è arrivato");
    expect(h).toContain('href="https://www.instagram.com/p/ABC/"');
    expect(h).toContain(">apri il post<");
    // P2 is not in parents: the owner comes from the replies
    expect(h).toContain("Post di @overskin");
    expect(h).toContain('aria-label="Commenti al post di @VeraLab: 2 mention"');
    expect(h.indexOf("Post di @VeraLab")).toBeLessThan(h.indexOf("Post di @overskin"));
    expect(h).not.toContain(NO_THREADS_TEXT);
  });
  it("«proprietario non indicato» when nobody says who owns the post; unsafe links are not rendered", () => {
    const h = render([row({ reply: true, tu: "X" })], { X: { a: "", x: "", u: "javascript:alert(1)" } });
    expect(h).toContain("proprietario non indicato");
    expect(h).not.toContain("javascript:");
  });
  it("shows the first 50 posts with a note when there are more", () => {
    const rs = Array.from({ length: 52 }, (_, i) => row({ reply: true, tu: `T${i}` }));
    const h = render(rs);
    expect((h.match(/Post · proprietario non indicato/g) ?? []).length).toBe(50);
    expect(h).toContain("Mostro i 50 post con più commenti su 52.");
  });
  it("clear empty state when no comment is linked to a post (old technical sentence gone)", () => {
    const h = render([row({ reply: true, tu: "" }), row({})]);
    expect(h).toContain(NO_THREADS_TEXT);
    expect(h).not.toContain("non indicano a quale post rispondono");
  });
});

import { threadGroups } from "@/lib/lens/series";
import { autoInsights } from "@/lib/lens/insights";
import { excerpt, threadCells } from "./ConversazioniSection";

describe("Risposte · fallbacks without the parent post", () => {
  const owners = [{ k: "veralab", n: "VeraLab", c: 10 }];
  const rs = [
    row({ reply: true, tu: "T1", ow: "veralab", u: "javascript:x" }),
    row({ reply: true, tu: "T1", ow: "veralab", u: "https://www.instagram.com/p/ABC/#18012345" }),
    row({ reply: true, tu: "T2", ow: "veralab" }),
  ];
  it("link = a reply's url without the #fragment (http/https only); owner = most frequent ow shown as owners[].n", () => {
    const { list } = threadGroups(rs, {}, 50, owners);
    expect(list[0]).toMatchObject({ key: "T1", owner: "VeraLab", url: "https://www.instagram.com/p/ABC/" });
    expect(list[1]).toMatchObject({ key: "T2", owner: "VeraLab", url: "" });
    expect(list[0].parent).toBeNull();
  });
  it("the table and the Insight name the same owner", () => {
    const payload: LensPayload = { rows: rs, days, total: 3, undated: 0, themes: [], brands: [], channels: [], parents: {}, owners, own_accounts: [] };
    const ctx: SectionCtx = { projectId: 1, payload, rows: rs, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go: () => {},
      tabs: { ...FIRST_TABS, conversazioni: "risposte" }, setTab: () => {} };
    const h = renderToStaticMarkup(<ConversazioniSection {...ctx} />);
    expect(h).toContain("Post di @VeraLab");
    expect(h).toContain('href="https://www.instagram.com/p/ABC/"');
    const o = autoInsights(rs, ctx.prev, ctx.filters, days, {}, owners);
    expect(o.risposte.flatMap((i) => i.parts).map((p) => (typeof p === "string" ? p : (p as { b: string }).b)).join("")).toContain("sotto il post di @VeraLab");
    expect(o.risposte[0].title).toBe("Commenti al post di @VeraLab");
  });
});

describe("Risposte · cells", () => {
  const t = threadGroups([
    row({ reply: true, tu: "P", s: "positive" }), row({ reply: true, tu: "P", s: "negative" }), row({ reply: true, tu: "P", s: "negative" }),
  ], { P: { a: "VeraLab", x: "Il nuovo siero vitamina C è arrivato nei negozi di tutta Italia da oggi", u: "" } }).list[0];
  const cells = threadCells(t) as { rows?: LensRow[]; title?: string }[];
  it("each sentiment cell opens only the comments of that sentiment", () => {
    expect(cells[2].rows!.map((r) => r.s)).toEqual(["positive"]);
    expect(cells[3].rows).toEqual([]);
    expect(cells[4].rows!.map((r) => r.s)).toEqual(["negative", "negative"]);
    expect(cells[4].title).toBe("Commenti al post di @VeraLab · negativi");
    expect(cells[1].rows).toHaveLength(3);
  });
  it("the post cell's accessible name includes an excerpt of the post", () => {
    expect(cells[0].title).toBe("Commenti al post di @VeraLab «Il nuovo siero vitamina C è arrivato nei negozi di tutta…»");
    expect(excerpt("breve", 60)).toBe("breve");
  });
});

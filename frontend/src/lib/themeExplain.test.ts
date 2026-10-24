import { describe, expect, it } from "vitest";
import { compactText, droppedText, overlapText, shareText, summaryText, visibleKeywords } from "./themeExplain";

const S = { themes_with_posts: 8, classified: 67384, unclassified: 7938, total: 75322, covered_pct: 89.5, unclassified_pct: 10.5, multi_theme: 20000, multi_pct: 29.7 };

describe("themeExplain", () => {
  it("summarises coverage, unclassified and overlap in italian", () => {
    expect(summaryText(S)).toBe("8 temi coprono il 89,5% delle menzioni · 10,5% non classificate · 29,7% delle classificate è in più di un tema");
    expect(summaryText({ ...S, themes_with_posts: 1 })).toContain("1 tema copre il 89,5%");
  });
  it("formats the share of total", () => {
    expect(shareText(0.6797)).toBe("68,0% delle menzioni");
    expect(shareText(undefined)).toBeNull();
  });
  it("describes overlap, including none", () => {
    expect(overlapText({ multi: 0, multi_pct: 0, with: [] })).toBe("Nessuna menzione condivisa con altri temi");
    expect(overlapText({ multi: 2, multi_pct: 66.7, with: [{ id: "f", name: "Fiere", count: 2 }, { id: "g", name: "Gioco", count: 1 }] }))
      .toBe("Il 66,7% delle sue menzioni è anche in: Fiere (2), Gioco (1)");
    expect(overlapText(undefined)).toBeNull();
  });
  it("explains dropped keywords with a readable reason", () => {
    const name = (id: string) => ({ gioco: "Gioco" }[id] ?? id);
    expect(droppedText({ theme: "gioco", keyword: "bonus", reason: "generic" }, name)).toBe("«bonus» in Gioco: troppo generica (compare in oltre metà dei testi)");
    expect(droppedText({ theme: "x", keyword: "dogane", reason: "brand" }, name)).toBe("«dogane» in x: è un brand tracciato");
    expect(droppedText({ theme: "x", keyword: "AI", reason: "boh" }, name)).toContain("boh");
  });
  it("limits visible keywords and counts the hidden ones", () => {
    expect(visibleKeywords(undefined)).toEqual({ shown: [], hidden: 0 });
    expect(visibleKeywords(["a", "b", "c"], 2)).toEqual({ shown: ["a", "b"], hidden: 1 });
  });
  it("compacts text", () => {
    expect(compactText("  a   b \n c ")).toBe("a b c");
    expect(compactText("x".repeat(200)).length).toBe(161);
  });
});

import { describe, expect, it } from "vitest";
import { themeInsights } from "./themeInsights";
import type { LensRow } from "./types";

const row = (id: number, t: string[], s: LensRow["s"] = "neutral"): LensRow =>
  ({ id, d: "2026-10-01", p: "x", s, t, pr: [], a: "", ak: "", r: 0, i: 0, dom: "", reply: false, tu: "", ow: "", media: false, u: "" });
const many = (n: number, t: string[], s: LensRow["s"], from = 0) => Array.from({ length: n }, (_, i) => row(from + i, t, s));

describe("themeInsights", () => {
  it("is empty when no row has a theme", () => {
    expect(themeInsights([row(1, [])], [], false)).toEqual([]);
  });
  it("names the most discussed theme with its share", () => {
    const rows = [...many(30, ["Energia"], "neutral"), ...many(10, ["Auto"], "neutral", 100)];
    const [first] = themeInsights(rows, [], false);
    expect(first.parts).toContainEqual({ b: "Energia" });
    expect(first.parts.join("")).toContain("75%");
  });
  it("flags the most critical theme only when it has enough mentions", () => {
    const rows = [...many(12, ["Auto"], "negative"), ...many(3, ["Rari"], "negative", 100), ...many(20, ["Energia"], "positive", 200)];
    const ins = themeInsights(rows, [], false);
    expect(ins.find((i) => i.kind === "rapporto")?.parts).toContainEqual({ b: "Auto" });
    expect(ins.some((i) => i.parts.some((p) => typeof p === "object" && p.b === "Rari"))).toBe(false);
  });
  it("priority: what grew first, then the most critical, then the most discussed; at most 3, each with rows", () => {
    const rows = [...many(25, ["Energia"], "neutral"), ...many(12, ["Auto"], "negative", 100)];
    const prev = many(10, ["Energia"], "neutral", 200);
    const ins = themeInsights(rows, prev, true);
    expect(ins.map((i) => i.kind)).toEqual(["confronto", "rapporto", "concentrazione"]);
    expect(ins.every((i) => (i.rows?.length ?? 0) > 0)).toBe(true);
  });
  it("reports growth against the previous window, only when there is one", () => {
    const rows = many(25, ["Energia"], "neutral");
    const prev = many(10, ["Energia"], "neutral", 100);
    expect(themeInsights(rows, prev, true).some((i) => i.parts.join("").includes("cresciuto di 15"))).toBe(true);
    expect(themeInsights(rows, prev, false).some((i) => i.parts.join("").includes("cresciuto"))).toBe(false);
  });
});

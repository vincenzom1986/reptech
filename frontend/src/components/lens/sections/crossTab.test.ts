import { describe, expect, it } from "vitest";
import type { LensRow } from "@/lib/lens/types";
import { crossTab } from "./crossTab";

const row = (id: number, d: string, t: string[]): LensRow => ({
  id, d, p: "x", s: "neutral", t, pr: [], a: "", ak: "", r: 0, i: 0, dom: "", reply: false, tu: "", ow: "", media: false, u: "",
});

describe("crossTab", () => {
  const rows = [row(1, "2026-01-05", ["A"]), row(2, "2026-01-06", ["A", "B"]), row(3, "2026-02-01", ["A"]), row(4, "2026-02-02", ["B"])];
  it("ranks labels and splits by month", () => {
    const x = crossTab(rows, "t", ["2026-01", "2026-02"]);
    expect(x.labels).toEqual(["A", "B"]);
    expect(x.cells[0].map((c) => c.length)).toEqual([2, 1]);
    expect(x.cells[1].map((c) => c.length)).toEqual([1, 1]);
  });
  it("respects topN and handles empty", () => {
    expect(crossTab(rows, "t", ["2026-01"], 1).labels).toEqual(["A"]);
    expect(crossTab([], "t", ["2026-01"]).labels).toEqual([]);
  });
  it("gives empty cells for months without rows", () => {
    const x = crossTab(rows, "t", ["2025-12"]);
    expect(x.cells[0][0]).toEqual([]);
  });
});

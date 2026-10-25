import { describe, expect, it } from "vitest";
import { untaggedCoverage, untaggedSentence, untaggedThemes } from "./untagged";
import type { LensRow } from "./types";

const row = (t: string[]) => ({ t }) as unknown as LensRow;

describe("untagged coverage", () => {
  const rows = [row([]), row([]), row(["A"]), row(["A"]), row(["A"])];
  it("is the single source for banner and Temi header", () => {
    expect(untaggedCoverage(rows, 2)).toEqual({ untagged: 2, total: 5, pct: 40 });
    expect(untaggedThemes(rows, 2)).toEqual({ count: 2, pct: 40 });
  });
  it("is null without themes or rows, and the banner keeps its 20% threshold", () => {
    expect(untaggedCoverage(rows, 0)).toBeNull();
    expect(untaggedCoverage([], 2)).toBeNull();
    expect(untaggedThemes([row([]), ...Array(9).fill(row(["A"]))], 2)).toBeNull();
    expect(untaggedCoverage([row([]), ...Array(9).fill(row(["A"]))], 2)?.pct).toBe(10);
  });
  it("header sentence", () => {
    expect(untaggedSentence(2767, 8589)).toBe("32% delle mention con data senza nessun tema (2.767 di 8.589)");
  });
});

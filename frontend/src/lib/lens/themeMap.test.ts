import { describe, expect, it } from "vitest";
import { cellIntensity, coThemes, median, quadrantOf, themeMatrix, themePriority } from "./themeMap";
import { row } from "./fixtures";

const rs = [
  // A: 4 mentions, 2 negative (one also B), one without sentiment
  row({ t: ["A", "B"], s: "negative", r: 100 }), row({ t: ["A"], s: "negative", r: 0 }), row({ t: ["A"], s: null, r: 50 }), row({ t: ["A", "C"], s: "positive" }),
  // B: 3 mentions (one shared with A, negative)
  row({ t: ["B"], s: "positive" }), row({ t: ["B", "C"], s: "neutral", r: 10 }),
  // C: 2 mentions, 0 negative
  // none
  row({ t: [], s: "negative" }),
];

describe("median", () => {
  it("odd, even, empty", () => {
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 3, 2])).toBe(2.5);
    expect(median([])).toBe(0);
  });
});

describe("themePriority", () => {
  it("volume counts rows without sentiment; negShare on the volume; reach summed; themes with 0 mentions left out", () => {
    const p = themePriority(rs, ["A", "B", "C", "Vuoto"]);
    expect(p.points.map((x) => x.theme)).toEqual(["A", "B", "C"]);
    const a = p.points[0];
    expect(a).toMatchObject({ volume: 4, neg: 2, negShare: 0.5, reach: 150 });
    expect(a.rows).toHaveLength(4);
    expect(p.medianVolume).toBe(3);
    expect(p.medianNegShare).toBeCloseTo(1 / 3);
  });
  it("quadrants: strictly above the median is high; no negatives is never «presidiare/monitorare»", () => {
    const p = themePriority(rs, ["A", "B", "C"]);
    expect(Object.fromEntries(p.points.map((x) => [x.theme, x.quadrant]))).toEqual({ A: "presidiare", B: "nicchia", C: "nicchia" });
    expect(quadrantOf(10, 0.1, 5, 0.05)).toBe("presidiare");
    expect(quadrantOf(1, 0.1, 5, 0.05)).toBe("monitorare");
    expect(quadrantOf(10, 0, 5, 0.05)).toBe("forza");
    expect(quadrantOf(5, 0.05, 5, 0.05)).toBe("nicchia");
  });
  it("no rows, no themes: empty and no NaN", () => {
    expect(themePriority([], ["A"])).toEqual({ points: [], medianVolume: 0, medianNegShare: 0 });
    expect(themePriority(rs, [])).toEqual({ points: [], medianVolume: 0, medianNegShare: 0 });
  });
  it("a theme repeated in the same row counts once", () => {
    expect(themePriority([row({ t: ["A", "A"] })], ["A"]).points[0].volume).toBe(1);
  });
});

describe("coThemes", () => {
  it("other themes by shared mentions; sentiment split without null; share of the chosen theme", () => {
    const c = coThemes(rs, "A");
    expect(c.map((x) => x.theme)).toEqual(["B", "C"]);
    expect(c[0]).toMatchObject({ shared: 1, neg: 1, pos: 0, neu: 0, shareOfTheme: 0.25 });
    const withNull = coThemes([row({ t: ["X", "Y"], s: null }), row({ t: ["X", "Y"], s: "positive" })], "X");
    expect(withNull[0]).toMatchObject({ shared: 2, pos: 1, neu: 0, neg: 0, shareOfTheme: 1 });
  });
  it("ties by name; unknown theme or no rows → []", () => {
    expect(coThemes([row({ t: ["X", "Z"] }), row({ t: ["X", "Y"] })], "X").map((x) => x.theme)).toEqual(["Y", "Z"]);
    expect(coThemes(rs, "Nessuno")).toEqual([]);
    expect(coThemes([], "A")).toEqual([]);
  });
});

describe("themeMatrix", () => {
  it("diagonal = total of the theme, symmetric off-diagonal counts, negative share, max off diagonal", () => {
    const m = themeMatrix(rs, ["C", "B", "A"]);
    expect(m.themes).toEqual(["A", "B", "C"]);
    expect(m.cells.map((l, i) => l[i].count)).toEqual([4, 3, 2]);
    expect(m.cells[0][1]).toMatchObject({ count: 1, neg: 1, negShare: 1 });
    expect(m.cells[1][0].count).toBe(1);
    expect(m.cells[1][2]).toMatchObject({ count: 1, neg: 0, negShare: 0 });
    expect(m.maxOffDiagonal).toBe(1);
    expect(m.hidden).toBe(0);
  });
  it("keeps the largest `max` themes and counts the others; nothing shared → max 0", () => {
    const m = themeMatrix(rs, ["A", "B", "C", "Vuoto"], 2);
    expect(m.themes).toEqual(["A", "B"]);
    expect(m.hidden).toBe(1);
    const solo = themeMatrix([row({ t: ["A"] }), row({ t: ["B"] })], ["A", "B"]);
    expect(solo.maxOffDiagonal).toBe(0);
    expect(solo.cells[0][1]).toMatchObject({ count: 0, negShare: 0 });
  });
  it("intensity: normalised, clamped, 0 without a maximum", () => {
    expect(cellIntensity(5, 10)).toBe(0.5);
    expect(cellIntensity(20, 10)).toBe(1);
    expect(cellIntensity(3, 0)).toBe(0);
  });
});

import { describe, expect, it } from "vitest";
import { kpiValueFontSize, sharedKpiFontSize } from "./kpiFont";

describe("kpiValueFontSize", () => {
  it("long numbers shrink to the tile width (container query units)", () => {
    expect(kpiValueFontSize("25.476.660")).toBe("min(28px, 16.1cqi)");
  });
  it("short numbers stay at 28px (the cap wins)", () => {
    expect(kpiValueFontSize("478")).toBe("min(28px, 40.3cqi)");
    expect(kpiValueFontSize("")).toBe("min(28px, 40.3cqi)");
  });
  it("longer text shrinks further", () => {
    expect(kpiValueFontSize("1.234.567.890")).toBe("min(28px, 12.4cqi)");
  });
});

describe("sharedKpiFontSize", () => {
  it("is the size of the longest value of the row, applied to all the tiles", () => {
    expect(sharedKpiFontSize(["478", "25.476.660", "1.432"])).toBe(kpiValueFontSize("25.476.660"));
  });
  it("is the default size for an empty row", () => {
    expect(sharedKpiFontSize([])).toBe(kpiValueFontSize(""));
  });
});

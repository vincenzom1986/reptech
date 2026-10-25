import { describe, expect, it } from "vitest";
import { niceScale } from "./scale";

describe("niceScale", () => {
  it("picks round steps with at most 5 ticks", () => {
    expect(niceScale(419)).toEqual({ max: 500, ticks: [100, 200, 300, 400, 500] });
    expect(niceScale(102)).toEqual({ max: 150, ticks: [50, 100, 150] });
    expect(niceScale(7)).toEqual({ max: 8, ticks: [2, 4, 6, 8] });
    expect(niceScale(100)).toEqual({ max: 100, ticks: [20, 40, 60, 80, 100] });
  });
  it("falls back to 1..4 for empty or negative input", () => {
    expect(niceScale(0)).toEqual({ max: 4, ticks: [1, 2, 3, 4] });
    expect(niceScale(-3)).toEqual({ max: 4, ticks: [1, 2, 3, 4] });
  });
});

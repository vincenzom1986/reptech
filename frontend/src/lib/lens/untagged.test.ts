import { describe, expect, it } from "vitest";
import { row } from "./fixtures";
import { UNTAGGED_NOTICE_MIN, untaggedThemes } from "./untagged";

describe("untaggedThemes", () => {
  it("is silent when the project has no themes", () => {
    expect(untaggedThemes([row({ t: [] })], 0)).toBeNull();
  });
  it("is silent below the threshold", () => {
    expect(UNTAGGED_NOTICE_MIN).toBe(0.2);
    const rows = [...Array(6).fill(0).map(() => row({ t: ["A"] })), row({ t: [] })]; // 1 of 7 = 14%
    expect(untaggedThemes(rows, 2)).toBeNull();
  });
  it("reports count and rounded percentage at or above the threshold", () => {
    const rows = [row({ t: ["A"] }), row({ t: [] }), row({ t: [] }), row({ t: ["A", "B"] })];
    expect(untaggedThemes(rows, 2)).toEqual({ count: 2, pct: 50 });
  });
});

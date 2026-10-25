import { describe, expect, it } from "vitest";
import { countUpValue } from "./useCountUp";

describe("countUpValue", () => {
  it("interpolates from 0 to the target and clamps the progress", () => {
    expect(countUpValue(1432, 0)).toBe(0);
    expect(countUpValue(1432, 0.5)).toBe(716);
    expect(countUpValue(1432, 1)).toBe(1432);
    expect(countUpValue(1432, 2)).toBe(1432);
    expect(countUpValue(1432, -1)).toBe(0);
  });
});

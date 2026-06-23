import { describe, it, expect } from "vitest";
import { pctLabel } from "./peakFormat";

describe("pctLabel", () => {
  it("formats positive and negative pct", () => {
    expect(pctLabel(979)).toBe("↑979%");
    expect(pctLabel(-12)).toBe("↓12%");
  });
});

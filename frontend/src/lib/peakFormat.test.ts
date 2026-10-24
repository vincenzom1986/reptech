import { describe, it, expect } from "vitest";
import { pctLabel } from "./peakFormat";

describe("pctLabel", () => {
  it("formats positive and negative pct", () => {
    expect(pctLabel(979)).toBe("↑979%");
    expect(pctLabel(-12)).toBe("↓12%");
  });
});

import { extremeLabelPosition } from "./peakFormat";

describe("extremeLabelPosition", () => {
  it("keeps top/bottom for points in the middle of the series", () => {
    expect(extremeLabelPosition(3, 9, "top")).toBe("top");
    expect(extremeLabelPosition(3, 9, "bottom")).toBe("bottom");
  });
  it("moves the label to the right on the first point (never over the axis ticks)", () => {
    expect(extremeLabelPosition(0, 9, "bottom")).toBe("right");
    expect(extremeLabelPosition(0, 9, "top")).toBe("right");
  });
  it("moves the label to the left on the last point", () => {
    expect(extremeLabelPosition(9, 9, "top")).toBe("left");
    expect(extremeLabelPosition(9, 9, "bottom")).toBe("left");
  });
  it("uses the right side when the series has a single point", () => {
    expect(extremeLabelPosition(0, 0, "top")).toBe("right");
  });
});

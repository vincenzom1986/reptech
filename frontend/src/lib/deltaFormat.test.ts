import { describe, it, expect } from "vitest";
import { deltaLabel } from "./deltaFormat";

describe("deltaLabel", () => {
  it("formats up/down/flat and null", () => {
    expect(deltaLabel(5.2)).toEqual({ text: "↑ +5.2", tone: "up" });
    expect(deltaLabel(-3.1)).toEqual({ text: "↓ -3.1", tone: "down" });
    expect(deltaLabel(0)).toEqual({ text: "=", tone: "flat" });
    expect(deltaLabel(null)).toBeNull();
  });
});

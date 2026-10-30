import { describe, expect, it } from "vitest";
import { nextRovingIndex } from "./roving";

describe("nextRovingIndex", () => {
  it("arrows move by one without wrapping", () => {
    expect(nextRovingIndex(0, "ArrowDown", 3)).toBe(1);
    expect(nextRovingIndex(0, "ArrowRight", 3)).toBe(1);
    expect(nextRovingIndex(2, "ArrowDown", 3)).toBe(2);
    expect(nextRovingIndex(1, "ArrowUp", 3)).toBe(0);
    expect(nextRovingIndex(0, "ArrowLeft", 3)).toBe(0);
  });
  it("Home/End go to the ends; other keys (Tab, Enter) are left to the browser", () => {
    expect(nextRovingIndex(1, "Home", 5)).toBe(0);
    expect(nextRovingIndex(1, "End", 5)).toBe(4);
    expect(nextRovingIndex(1, "Tab", 5)).toBeNull();
    expect(nextRovingIndex(1, "Enter", 5)).toBeNull();
    expect(nextRovingIndex(0, "ArrowDown", 0)).toBeNull();
  });
});

import { describe, it, expect } from "vitest";
import { nameMatches } from "./confirmName";

describe("nameMatches", () => {
  it("matches exactly after trimming", () => {
    expect(nameMatches("  Brand X ", "Brand X")).toBe(true);
    expect(nameMatches("Brand X", "Brand X")).toBe(true);
  });
  it("rejects partial or empty input", () => {
    expect(nameMatches("Brand", "Brand X")).toBe(false);
    expect(nameMatches("", "Brand X")).toBe(false);
  });
});

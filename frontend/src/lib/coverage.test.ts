import { describe, it, expect } from "vitest";
import { fieldCoverage } from "./coverage";

describe("fieldCoverage", () => {
  it("flags which recommended fields are covered by a mapping", () => {
    const cov = fieldCoverage({ colA: "text", colB: "channel" });
    const byField = Object.fromEntries(cov.map((c) => [c.field, c.covered]));
    expect(byField["text"]).toBe(true);
    expect(byField["channel"]).toBe(true);
    expect(byField["published_at"]).toBe(false);
    expect(byField["author_handle"]).toBe(false);
    expect(byField["sentiment"]).toBe(false);
    expect(cov).toHaveLength(5);
  });
});

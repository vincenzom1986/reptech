import { describe, expect, it } from "vitest";
import { toAnalyticsFilters } from "./themeFilters";
import type { LensFilters } from "./filters";

const base: LensFilters = { period: "", from: "", to: "", channel: "", theme: "", brand: "" };

describe("toAnalyticsFilters", () => {
  it("maps period, channel and brand", () => {
    expect(toAnalyticsFilters({ ...base, from: "2026-01-01", to: "2026-02-01", channel: "X", brand: "ACME" }))
      .toEqual({ from: "2026-01-01", to: "2026-02-01", channel: "X", brand: "ACME" });
  });
  it("leaves out empty values", () => {
    expect(toAnalyticsFilters(base)).toEqual({});
    expect(toAnalyticsFilters({ ...base, channel: "X" })).toEqual({ channel: "X" });
  });
});

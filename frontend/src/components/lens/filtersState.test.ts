import { describe, expect, it } from "vitest";
import { filtersReducer } from "./filtersState";
import type { LensFilters } from "@/lib/lens";

const base: LensFilters = { period: "", from: "2026-01-01", to: "2026-03-31", channel: "", theme: "", brand: "" };

describe("filtersReducer", () => {
  it("period sets the range", () => {
    const s = filtersReducer(base, { type: "period", period: "2026-02", range: ["2026-02-01", "2026-02-28"] });
    expect(s).toMatchObject({ period: "2026-02", from: "2026-02-01", to: "2026-02-28" });
  });
  it("custom period keeps the range", () => {
    const s = filtersReducer(base, { type: "period", period: "custom", range: ["", ""] });
    expect(s).toMatchObject({ period: "custom", from: base.from, to: base.to });
  });
  it("editing a date switches to custom", () => {
    expect(filtersReducer(base, { type: "from", value: "2026-02-01" })).toMatchObject({ period: "custom", from: "2026-02-01" });
  });
  it("swaps when from > to", () => {
    expect(filtersReducer(base, { type: "from", value: "2026-05-01" })).toMatchObject({ from: "2026-03-31", to: "2026-05-01" });
    expect(filtersReducer(base, { type: "to", value: "2025-12-01" })).toMatchObject({ from: "2025-12-01", to: "2026-01-01" });
  });
  it("quick sets custom range", () => {
    expect(filtersReducer(base, { type: "quick", range: ["2026-03-25", "2026-03-31"] })).toMatchObject({ period: "custom", from: "2026-03-25" });
  });
  it("channel/theme/brand and reset", () => {
    const s = filtersReducer(base, { type: "channel", value: "Twitter" });
    expect(s.channel).toBe("Twitter");
    expect(filtersReducer(s, { type: "reset", filters: base })).toEqual(base);
  });
});

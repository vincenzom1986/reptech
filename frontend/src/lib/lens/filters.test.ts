import { describe, expect, it } from "vitest";
import { applyFilters, defaultFilters, periodOptions, previousWindow, quickRange, rangeForPeriod, shiftDay, spanDays } from "./filters";
import { row } from "./fixtures";

const days = { first: "2026-01-01", last: "2026-09-30" };

describe("filters", () => {
  it("defaultFilters covers the whole data", () => {
    expect(defaultFilters(days)).toMatchObject({ period: "", from: "2026-01-01", to: "2026-09-30", channel: "", theme: "", brand: "" });
    expect(defaultFilters(null).from).toBe("");
  });
  it("shiftDay / spanDays use UTC and are inclusive", () => {
    expect(shiftDay("2026-03-01", -1)).toBe("2026-02-28");
    expect(shiftDay("2024-03-01", -1)).toBe("2024-02-29");
    expect(spanDays("2026-09-01", "2026-09-30")).toBe(30);
    expect(spanDays("2026-09-01", "2026-09-01")).toBe(1);
  });
  it("quickRange ends on the last day and clamps to the first", () => {
    expect(quickRange(7, days)).toEqual(["2026-09-24", "2026-09-30"]);
    expect(quickRange(30, { first: "2026-09-20", last: "2026-09-30" })).toEqual(["2026-09-20", "2026-09-30"]);
  });
  it("periodOptions lists quarters then months, newest first", () => {
    const o = periodOptions([row({ d: "2026-01-05" }), row({ d: "2026-08-01" }), row({ d: "2025-12-31" })]);
    expect(o.map((x) => x.value)).toEqual(["", "2026-Q3", "2026-Q1", "2025-Q4", "2026-08", "2026-01", "2025-12", "custom"]);
    expect(o[0].label).toBe("Tutto il periodo");
    expect(o[1].label).toBe("Trimestre 2026-Q3");
    expect(o[4].label).toBe("Mese 2026-08");
    expect(o[7].label).toBe("Personalizzato");
  });
  it("rangeForPeriod handles quarters, month ends and leap years", () => {
    expect(rangeForPeriod("2026-Q3", days)).toEqual(["2026-07-01", "2026-09-30"]);
    expect(rangeForPeriod("2026-Q1", days)).toEqual(["2026-01-01", "2026-03-31"]);
    expect(rangeForPeriod("2024-02", days)).toEqual(["2024-02-01", "2024-02-29"]);
    expect(rangeForPeriod("2026-02", days)).toEqual(["2026-02-01", "2026-02-28"]);
    expect(rangeForPeriod("2026-12", days)).toEqual(["2026-12-01", "2026-12-31"]);
    expect(rangeForPeriod("", days)).toEqual(["2026-01-01", "2026-09-30"]);
    expect(rangeForPeriod("custom", days)).toEqual(["2026-01-01", "2026-09-30"]);
  });
  it("applyFilters honours dates, channel, theme, brand", () => {
    const rows = [
      row({ d: "2026-09-01", p: "X", t: ["A"], pr: ["Eni"] }),
      row({ d: "2026-09-02", p: "Y", t: ["A", "B"] }),
      row({ d: "2026-10-01", p: "X" }),
    ];
    const f = { ...defaultFilters(days), from: "2026-09-01", to: "2026-09-30" };
    expect(applyFilters(rows, f).length).toBe(2);
    expect(applyFilters(rows, { ...f, channel: "X" }).length).toBe(1);
    expect(applyFilters(rows, { ...f, theme: "B" }).length).toBe(1);
    expect(applyFilters(rows, { ...f, brand: "Eni" }).length).toBe(1);
  });
  it("previousWindow: equal-length window before, has flag", () => {
    const rows = [row({ d: "2026-09-05" }), row({ d: "2026-09-15" }), row({ d: "2026-08-25", p: "Z" })];
    const f = { ...defaultFilters(days), from: "2026-09-11", to: "2026-09-20" };
    const w = previousWindow(rows, f, days);
    expect(w).toMatchObject({ from: "2026-09-01", to: "2026-09-10", has: true });
    expect(w.rows.map((r) => r.d)).toEqual(["2026-09-05"]);
    expect(previousWindow(rows, { ...f, channel: "Z" }, days).rows.length).toBe(0);
    const early = previousWindow(rows, { ...f, from: "2026-01-05", to: "2026-01-20" }, days);
    expect(early.has).toBe(false);
    expect(previousWindow(rows, f, null).has).toBe(false);
  });
});

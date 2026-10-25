import { describe, expect, it } from "vitest";
import { formatDay, formatDayShort, formatRangeIt, parseDayIt } from "./dateIt";

describe("dateIt", () => {
  it("formatDay", () => {
    expect(formatDay("2026-10-14")).toBe("14/10/2026");
    expect(formatDay("2026-10-14T10:20:00")).toBe("14/10/2026");
    expect(formatDay("")).toBe("");
  });
  it("formatDayShort", () => {
    expect(formatDayShort("2026-10-14")).toBe("mer 14 ott");
    expect(formatDayShort("2026-10-18")).toBe("dom 18 ott");
    expect(formatDayShort("")).toBe("");
  });
  it("formatRangeIt", () => {
    expect(formatRangeIt("2026-10-01", "2026-10-23")).toBe("1-23 ottobre 2026");
    expect(formatRangeIt("2026-10-14", "2026-10-14")).toBe("14 ottobre 2026");
    expect(formatRangeIt("2026-10-01", "2026-11-23")).toBe("1 ott - 23 nov 2026");
    expect(formatRangeIt("2025-10-01", "2026-10-23")).toBe("01/10/2025 - 23/10/2026");
  });
  it("parseDayIt", () => {
    expect(parseDayIt("14/10/2026")).toBe("2026-10-14");
    expect(parseDayIt(" 1/1/2026 ")).toBe("2026-01-01");
    for (const bad of ["", "14/10", "ab/cd/efgh", "31/02/2026", "00/01/2026", "29/02/2026"]) expect(parseDayIt(bad)).toBeNull();
    expect(parseDayIt("29/02/2028")).toBe("2028-02-29");
  });
});

import { formatDayMonth, formatMonthIt, formatMonthShortIt, resolveDateInput } from "./dateIt";
describe("dateIt months and input", () => {
  it("formatMonthIt / formatMonthShortIt", () => {
    expect(formatMonthIt("2026-10")).toBe("ottobre 2026");
    expect(formatMonthShortIt("2026-10")).toBe("ott 2026");
    expect(formatMonthIt("2026-01")).toBe("gennaio 2026");
    for (const bad of ["", "abc", "2026-13", "2026-00"]) { expect(formatMonthIt(bad)).toBe(bad); expect(formatMonthShortIt(bad)).toBe(bad); }
  });
  it("formatDayMonth", () => {
    expect(formatDayMonth("2026-10-01")).toBe("01/10");
    expect(formatDayMonth("")).toBe("");
  });
  it("resolveDateInput", () => {
    expect(resolveDateInput("14/10/2026", "2026-01-01")).toEqual({ iso: "2026-10-14", invalid: false });
    for (const bad of ["1/1", "31/02/2026", "abc", ""]) expect(resolveDateInput(bad, "2026-01-01")).toEqual({ iso: "2026-01-01", invalid: true });
    expect(resolveDateInput("", "")).toEqual({ iso: "", invalid: false });
  });
});

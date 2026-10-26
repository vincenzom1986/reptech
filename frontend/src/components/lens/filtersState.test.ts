import { describe, expect, it } from "vitest";
import { counterRows, counterText, filtersReducer } from "./filtersState";
import type { LensFilters, LensRow } from "@/lib/lens";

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

import { activeQuick, datasetStartNote } from "./filtersState";
import { quickRange } from "@/lib/lens";
import type { Days } from "@/lib/lens";

describe("activeQuick / datasetStartNote", () => {
  const days: Days = { first: "2026-01-01", last: "2026-03-31" };
  const f = (over: Partial<LensFilters>): LensFilters => ({ ...base, from: days.first, to: days.last, ...over });
  it("whole range with empty period is all", () => {
    expect(activeQuick(f({}), days)).toBe("all");
  });
  it("matches the quick ranges", () => {
    expect(activeQuick(f({ period: "custom", from: "2026-03-25", to: "2026-03-31" }), days)).toBe(7);
    expect(activeQuick(f({ period: "custom", from: "2026-03-02", to: "2026-03-31" }), days)).toBe(30);
    expect(activeQuick(f({ period: "custom", from: "2026-01-01", to: "2026-03-31" }), days)).toBe(90);
  });
  it("any other range is custom", () => {
    expect(activeQuick(f({ period: "custom", from: "2026-02-10", to: "2026-02-20" }), days)).toBe("custom");
    expect(activeQuick(f({ period: "2026-02", from: "2026-02-01", to: "2026-02-28" }), days)).toBe("custom");
  });
  it("note when 90 gg covers the whole short dataset", () => {
    const short: Days = { first: "2026-01-01", last: "2026-02-19" }; // 50 days
    const ff = f({ period: "custom", from: "2026-01-01", to: "2026-02-19" });
    expect(activeQuick(ff, short)).toBe(90);
    expect(datasetStartNote(ff, short)).toBe("Dati disponibili dal 01/01/2026: questo periodo li mostra tutti");
  });
  it("note for any preset longer than the data (7/14/30/90)", () => {
    const tiny: Days = { first: "2026-03-22", last: "2026-03-31" }; // 10 days
    const at = (n: 7 | 14 | 30 | 90) => { const [a, b] = quickRange(n, tiny); return f({ period: "custom", from: a, to: b }); };
    expect(datasetStartNote(at(14), tiny)).toBe("Dati disponibili dal 22/03/2026: questo periodo li mostra tutti");
    expect(datasetStartNote(at(30), tiny)).toBe("Dati disponibili dal 22/03/2026: questo periodo li mostra tutti");
    expect(datasetStartNote(at(90), tiny)).toBe("Dati disponibili dal 22/03/2026: questo periodo li mostra tutti");
    expect(datasetStartNote(at(7), tiny)).toBeNull();
  });
  it("no note when the range is a real window", () => {
    expect(datasetStartNote(f({ period: "custom", from: "2026-03-02", to: "2026-03-31" }), days)).toBeNull();
    expect(datasetStartNote(f({}), days)).toBeNull();
  });
});

describe("counterRows", () => {
  const mk = (t: string[]) => ({ d: "2026-02-01", p: "X", s: "positive", t, pr: [] }) as unknown as LensRow;
  const all = [mk(["A"]), mk(["B"]), mk([])];
  it("ignores the theme filter only where the Tema select is hidden", () => {
    const f = { ...base, theme: "A" };
    expect(counterRows(all, f, false)).toHaveLength(1);
    expect(counterRows(all, f, true)).toHaveLength(3);
  });
});

describe("counterText", () => {
  it("hidden when every dated mention is shown", () => expect(counterText(10, 10)).toBeNull());
  it("«N su T mention» when filtered, with grouped numbers", () => {
    expect(counterText(3, 10)).toBe("3 su 10 mention");
    expect(counterText(1234, 18624)).toBe("1.234 su 18.624 mention");
  });
});

import { onThemesTab } from "./filtersState";
import { FIRST_TABS } from "@/lib/nav";

describe("onThemesTab", () => {
  it("true only on the Temi tab of Temi e brand (Tema filter hidden there, shown on «Nel tempo e brand»)", () => {
    expect(onThemesTab("temi", FIRST_TABS)).toBe(true);
    expect(onThemesTab("temi", { ...FIRST_TABS, temi: "tempo" })).toBe(false);
    expect(onThemesTab("sintesi", FIRST_TABS)).toBe(false);
    expect(onThemesTab("conversazioni", FIRST_TABS)).toBe(false);
  });
});

import { sectionData } from "./filtersState";

describe("sectionData", () => {
  const mk = (d: string, t: string[]) => ({ d, p: "X", s: "positive", t, pr: [] }) as unknown as LensRow;
  // current window feb–mar; previous window (same length) falls in nov–gen
  const all = [mk("2026-02-01", ["A"]), mk("2026-02-02", ["B"]), mk("2026-01-10", ["A"]), mk("2026-01-11", ["B"])];
  const days = { first: "2025-01-01", last: "2026-03-31" };
  const f = { ...base, from: "2026-02-01", to: "2026-03-31", theme: "A" };
  it("Temi tab (Tema hidden): rows, previous window and filters ignore the Tema", () => {
    const d = sectionData(all, f, days, true);
    expect(d.filters.theme).toBe("");
    expect(d.rows).toHaveLength(2);
    expect(d.prev.rows).toHaveLength(2);
    expect(d).toEqual(sectionData(all, { ...f, theme: "" }, days, true));
  });
  it("other tabs: the Tema applies to rows and previous window", () => {
    const d = sectionData(all, f, days, false);
    expect(d.filters.theme).toBe("A");
    expect(d.rows).toHaveLength(1);
    expect(d.prev.rows).toHaveLength(1);
  });
  it("same rows as the counter", () => {
    for (const hide of [true, false]) expect(sectionData(all, f, days, hide).rows).toEqual(counterRows(all, f, hide));
  });
});

import { staleThreadFilters } from "./filtersState";

describe("thread filters state", () => {
  it("content / owner / excludeOwn actions and reset", () => {
    let s = filtersReducer(base, { type: "content", value: "comments" });
    s = filtersReducer(s, { type: "owner", value: "veralab" });
    s = filtersReducer(s, { type: "excludeOwn", value: true });
    expect(s).toMatchObject({ content: "comments", owner: "veralab", excludeOwn: true });
    expect(filtersReducer(s, { type: "reset", filters: base })).toEqual(base);
  });
  it("clears an owner no longer in the data and the switch when the list is empty", () => {
    const f = { ...base, owner: "gone", excludeOwn: true };
    expect(staleThreadFilters(f, [{ k: "veralab" }], [])).toEqual({ owner: "", excludeOwn: false });
    expect(staleThreadFilters({ ...base, owner: "veralab" }, [{ k: "veralab" }], ["veralab"])).toBeNull();
  });
});

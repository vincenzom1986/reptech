import { describe, expect, it } from "vitest";
import { byMonth, dailySeries, monthsOf, people, threads, topDays } from "./series";
import { defaultFilters } from "./filters";
import { row } from "./fixtures";

const days = { first: "2026-09-01", last: "2026-09-05" };

describe("series", () => {
  it("dailySeries zero-fills every day and counts requested sentiments", () => {
    const rows = [row({ d: "2026-09-02", s: "positive" }), row({ d: "2026-09-02", s: "negative" }), row({ d: "2026-09-04", s: "positive" }), row({ d: "2026-09-04", s: null })];
    const out = dailySeries(rows, defaultFilters(days), days, ["positive"]);
    expect(out.map((p) => p.d)).toEqual(["2026-09-01", "2026-09-02", "2026-09-03", "2026-09-04", "2026-09-05"]);
    expect(out.map((p) => p.counts.positive)).toEqual([0, 1, 0, 1, 0]);
    expect(out[1].counts.negative).toBe(0);
    expect(out[1].rows.length).toBe(1);
    expect(dailySeries([], { ...defaultFilters(days), from: "2026-09-05", to: "2026-09-01" }, days, ["positive"])).toEqual([]);
  });
  it("topDays returns the busiest days, ties chronological", () => {
    const rows = [
      row({ d: "2026-09-03", s: "positive" }), row({ d: "2026-09-03", s: "positive" }),
      row({ d: "2026-09-01", s: "positive" }), row({ d: "2026-09-02", s: "positive" }),
      row({ d: "2026-09-04", s: "negative" }), row({ d: "2026-09-05", s: "positive" }),
    ];
    const t = topDays(rows, ["positive"]);
    expect(t.map((x) => x[0])).toEqual(["2026-09-03", "2026-09-01", "2026-09-02"]);
    expect(topDays(rows, ["positive"], 1).length).toBe(1);
  });
  it("people ranks authors, excludes empty, picks best example", () => {
    const rows = [
      row({ s: "positive", a: "ann", r: 10, i: 1, p: "X" }), row({ s: "positive", a: "ann", r: 50, i: 9, p: "Y" }),
      row({ s: "positive", a: "bob", r: 5 }), row({ s: "positive", a: "" }), row({ s: "negative", a: "cat" }),
    ];
    const p = people(rows, "positive");
    expect(p.map((x) => x.author)).toEqual(["ann", "bob"]);
    expect(p[0]).toMatchObject({ mentions: 2, maxReach: 50, channel: "Y" });
    expect(p[0].example.i).toBe(9);
    const many = Array.from({ length: 30 }, (_, k) => row({ s: "negative", a: "u" + k }));
    expect(people(many, "negative").length).toBe(25);
  });
  it("threads groups replies by parent, ordered by count", () => {
    const rows = [
      row({ reply: true, tu: "p1", s: "positive" }), row({ reply: true, tu: "p2", s: "negative" }), row({ reply: true, tu: "p2", s: "negative" }),
      row({ reply: false, tu: "p3" }), row({ reply: true, tu: "" }),
    ];
    const t = threads(rows, { p2: { a: "z", x: "hello", u: "" } });
    expect(t.map((x) => x.key)).toEqual(["p2", "p1"]);
    expect(t[0].parent?.a).toBe("z");
    expect(t[0].counts.negative).toBe(2);
    expect(t[1].parent).toBeNull();
    expect(threads(rows, {}).every((x) => x.parent === null)).toBe(true);
  });
  it("monthsOf / byMonth", () => {
    const rows = [row({ d: "2026-09-01" }), row({ d: "2026-07-31" }), row({ d: "2026-09-30" })];
    expect(monthsOf(rows)).toEqual(["2026-07", "2026-09"]);
    expect(byMonth(rows).get("2026-09")!.length).toBe(2);
  });
});

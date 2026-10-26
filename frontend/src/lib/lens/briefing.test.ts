import { describe, expect, it } from "vitest";
import { inBrief, openTarget } from "./briefing";
import { autoInsights, type Insight } from "./insights";
import { defaultFilters } from "./filters";
import { row } from "./fixtures";
import { themeInsights } from "./themeInsights";

const days = { first: "2026-09-01", last: "2026-09-30" };
const f = defaultFilters(days);
const noPrev = { rows: [], from: "", to: "", has: false };
const rows = [
  row({ d: "2026-09-05", s: "negative", t: ["Prezzo"], pr: ["Eni"], a: "bob" }), row({ d: "2026-09-05", s: "negative", t: ["Prezzo"], a: "bob" }),
  row({ d: "2026-09-06", s: "positive", t: ["Gusto"], a: "ann", r: 40 }), row({ d: "2026-09-07", s: "neutral", media: true, p: "Blog" }),
];
const all = autoInsights(rows, noPrev, f, days, {});

describe("inBrief («In breve» of the Report)", () => {
  it("one line per menu section, with the new menu labels, in menu order", () => {
    const b = inBrief(all, themeInsights(rows, [], false));
    expect(b.map((x) => x.label)).toEqual(["Sintesi", "Sentiment", "Conversazioni", "Temi e brand"]);
  });
  it("each line is the first sentence of its section, with its place", () => {
    const b = inBrief(all, themeInsights(rows, [], false));
    expect(b[0].insight).toBe(all.sintesi[0]);
    expect(b[0].target).toEqual({ go: "sintesi" });
    expect(b[1].insight).toBe(all.negativo[0]);
    expect(b[1].target).toEqual({ go: "negativo" });
    expect(b[2].insight).toBe(all.rilevanti[0]);
    expect(b[2].target).toEqual({ go: "conversazioni", tab: "rilevanti" });
    expect(b[3].target).toEqual({ go: "temi" });
  });
  it("falls back to the next tab when the first has no sentence; Temi falls back to Nel tempo e brand", () => {
    const p: Insight = { parts: ["P"], rows: [row()], kind: "prodotto" };
    const x = { ...all, negativo: [{ parts: ["Nessuna mention negativa nel periodo selezionato."] }], positivo: [p], rilevanti: [], risposte: [], media: [] };
    const b = inBrief(x, []);
    expect(b.find((i) => i.id === "sentiment")?.target).toEqual({ go: "positivo" });
    expect(b.find((i) => i.id === "conversazioni")?.target).toEqual({ go: "community" });
    // the only Trend sentence here is the "no previous window" note: not a headline
    expect(b.find((i) => i.id === "temi")).toBeUndefined();
  });
  it("no data: no lines (state messages are not headlines)", () => {
    const e = autoInsights([], noPrev, f, days, {});
    expect(inBrief(e, [])).toEqual([]);
  });
  it("lines are distinct", () => {
    const b = inBrief(all, themeInsights(rows, [], false));
    const t = b.map((x) => (x.insight as Insight).parts.map((p) => (typeof p === "string" ? p : p.b)).join(""));
    expect(new Set(t).size).toBe(t.length);
  });
});

describe("openTarget («Vai alla sezione»)", () => {
  const record = () => {
    const calls: string[] = [];
    const go = (t: string) => calls.push(`go:${t}`);
    const setTab = (s: string, t: string) => calls.push(`tab:${s}=${t}`);
    return { calls, go, setTab };
  };
  it("Conversazioni on a tab other than the first: go to the page, then select that tab", () => {
    for (const tab of ["risposte", "media"] as const) {
      const r = record();
      openTarget({ go: "conversazioni", tab }, r.go, r.setTab);
      expect(r.calls).toEqual(["go:conversazioni", `tab:conversazioni=${tab}`]);
    }
  });
  it("shortcuts only go (the shortcut already picks the tab)", () => {
    for (const go of ["sintesi", "negativo", "positivo", "community", "temi", "trend"] as const) {
      const r = record();
      openTarget({ go }, r.go, r.setTab);
      expect(r.calls).toEqual([`go:${go}`]);
    }
  });
});

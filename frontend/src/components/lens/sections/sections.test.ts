import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import type { PrevWindow } from "@/lib/lens/filters";
import { hasQuestions, matchesQuery, negativoKpis, sentimentKpis, sentimentTabKpis, sintesiKpis, topByImpact } from "./kpis";

const noPrev: PrevWindow = { rows: [], from: "", to: "", has: false };
const prevOf = (rows: ReturnType<typeof row>[]): PrevWindow => ({ rows, from: "a", to: "b", has: true });

describe("sintesiKpis", () => {
  it("handles empty rows without dividing by zero", () => {
    const k = sintesiKpis([], noPrev);
    expect(k).toHaveLength(4);
    expect(k[1].value).toBe("–");
    expect(k.every((x) => x.delta === null)).toBe(true);
  });
  it("net sentiment delta is in points", () => {
    const cur = [row({ s: "positive" }), row({ s: "positive" }), row({ s: "positive" }), row({ s: "negative" })]; // +50
    const prev = prevOf([row({ s: "positive" }), row({ s: "negative" })]); // 0
    const k = sintesiKpis(cur, prev);
    expect(k[1].delta).toEqual({ text: "▲ 50 pt", tone: "up" });
  });
  it("four tiles: the positive/negative split lives in the balance bar, not in tiles", () => {
    expect(sintesiKpis([row()], noPrev).map((k) => k.label)).toEqual(["Mention", "Sentiment netto", "Reach", "Interazioni"]);
  });
  it("sums reach and interactions and drills only rows with a value", () => {
    const cur = [row({ r: 10, i: 2 }), row({ r: 5, i: 0 })];
    const k = sintesiKpis(cur, noPrev);
    expect(k[2].value).toBe("15");
    expect(k[2].rows).toHaveLength(2);
    expect(k[3].value).toBe("2");
    expect(k[3].rows).toHaveLength(1);
  });
});

describe("sentimentKpis / negativoKpis", () => {
  const rows = [row({ s: "positive", r: 4, i: 1 }), row({ s: "neutral", r: 1 }), row({ s: "negative", media: true }), row({ s: "negative" })];
  it("positive has 3 tiles, neutral 2", () => {
    expect(sentimentKpis(rows, "positive")).toHaveLength(3);
    expect(sentimentKpis(rows, "neutral")).toHaveLength(2);
    expect(sentimentKpis(rows, "positive")[0].sub).toBe("25% del totale");
  });
  it("no deltas without a previous window", () => {
    expect([...sentimentKpis(rows, "positive"), ...negativoKpis(rows)].every((k) => k.delta === null)).toBe(true);
  });
  it("negative delta is inverted: fewer is good (restored from the old Sintesi tile)", () => {
    const cur = [row({ s: "negative" })];
    expect(negativoKpis(cur, prevOf([row({ s: "negative" }), row({ s: "negative" })]))[0].delta).toEqual({ text: "▼ 1", tone: "up" });
    expect(negativoKpis(cur, prevOf([]))[0].delta).toEqual({ text: "▲ 1", tone: "down" });
  });
  it("Neutro deltas are neither good nor bad (grey), on count and reach", () => {
    const k = sentimentKpis([row({ s: "neutral", r: 5 })], "neutral", prevOf([row({ s: "neutral", r: 2 }), row({ s: "neutral" })]));
    expect(k[0].delta).toEqual({ text: "▼ 1", tone: "flat" });
    expect(k[1].delta).toEqual({ text: "▲ 3", tone: "flat" });
  });
  it("positive deltas are not inverted", () => {
    const k = sentimentKpis([row({ s: "positive", r: 5 })], "positive", prevOf([row({ s: "positive", r: 2 }), row({ s: "positive" })]));
    expect(k[0].delta).toEqual({ text: "▼ 1", tone: "down" });
    expect(k[1].delta).toEqual({ text: "▲ 3", tone: "up" });
  });
  it("negative from media", () => {
    const k = negativoKpis(rows);
    expect(k[0].value).toBe("2");
    expect(k[1].value).toBe("1");
    expect(negativoKpis([])[1].sub).toBe("– delle negative");
  });
});

describe("sentimentTabKpis", () => {
  it("each tab keeps its own tiles", () => {
    const rows = [row({ s: "positive" }), row({ s: "neutral", q: true }), row({ s: "neutral" }), row({ s: "negative", media: true })];
    expect(sentimentTabKpis(rows, "positive").map((k) => k.label)).toEqual(["Mention positive", "Reach del positivo", "Interazioni del positivo"]);
    expect(sentimentTabKpis(rows, "negative").map((k) => k.label)).toEqual(["Mention negative", "Negative da media (news, blog)"]);
    const neu = sentimentTabKpis(rows, "neutral");
    expect(neu.map((k) => k.label)).toEqual(["Mention neutre", "Reach del neutro", "Domande / richieste info"]);
    expect(neu[2].sub).toBe("50% delle neutre");
  });
  it("no questions tile without neutral questions (a flag on a negative row does not count)", () => {
    expect(sentimentTabKpis([row({ s: "neutral" })], "neutral")).toHaveLength(2);
    expect(sentimentTabKpis([row({ s: "neutral" }), row({ s: "negative", q: true })], "neutral")).toHaveLength(2);
  });
});

describe("helpers", () => {
  it("topByImpact orders by interactions then reach", () => {
    const a = row({ i: 1, r: 9 }), b = row({ i: 5, r: 0 }), c = row({ i: 1, r: 20 });
    expect(topByImpact([a, b, c], 2)).toEqual([b, c]);
  });
  it("matchesQuery looks at author, channel, themes, brands", () => {
    const r = row({ a: "Mario", p: "Twitter", t: ["Prezzi"], pr: ["Acme"] });
    for (const q of ["mari", "twit", "prez", "acm", " "]) expect(matchesQuery(r, q)).toBe(true);
    expect(matchesQuery(r, "zzz")).toBe(false);
  });
  it("hasQuestions only with the flag", () => {
    expect(hasQuestions([row()])).toBe(false);
    expect(hasQuestions([row({ q: true })])).toBe(true);
  });
});

import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import type { PrevWindow } from "@/lib/lens/filters";
import { hasQuestions, matchesQuery, negativoKpis, sentimentKpis, sintesiKpis, topByImpact } from "./kpis";

const noPrev: PrevWindow = { rows: [], from: "", to: "", has: false };
const prevOf = (rows: ReturnType<typeof row>[]): PrevWindow => ({ rows, from: "a", to: "b", has: true });

describe("sintesiKpis", () => {
  it("handles empty rows without dividing by zero", () => {
    const k = sintesiKpis([], noPrev);
    expect(k).toHaveLength(6);
    expect(k[1].value).toBe("–");
    expect(k[2].sub).toBe("– del totale");
    expect(k.every((x) => x.delta === null)).toBe(true);
  });
  it("net sentiment delta is in points", () => {
    const cur = [row({ s: "positive" }), row({ s: "positive" }), row({ s: "positive" }), row({ s: "negative" })]; // +50
    const prev = prevOf([row({ s: "positive" }), row({ s: "negative" })]); // 0
    const k = sintesiKpis(cur, prev);
    expect(k[1].delta).toEqual({ text: "▲ 50 pt", tone: "up" });
  });
  it("negative delta is inverted: fewer is good", () => {
    const cur = [row({ s: "negative" })];
    const prev = prevOf([row({ s: "negative" }), row({ s: "negative" })]);
    expect(sintesiKpis(cur, prev)[3].delta?.tone).toBe("up");
    expect(sintesiKpis(cur, prevOf([]))[3].delta?.tone).toBe("down");
  });
  it("sums reach and interactions and drills only rows with a value", () => {
    const cur = [row({ r: 10, i: 2 }), row({ r: 5, i: 0 })];
    const k = sintesiKpis(cur, noPrev);
    expect(k[4].value).toBe("15");
    expect(k[4].rows).toHaveLength(2);
    expect(k[5].value).toBe("2");
    expect(k[5].rows).toHaveLength(1);
  });
});

describe("sentimentKpis / negativoKpis", () => {
  const rows = [row({ s: "positive", r: 4, i: 1 }), row({ s: "neutral", r: 1 }), row({ s: "negative", media: true }), row({ s: "negative" })];
  it("positive has 3 tiles, neutral 2", () => {
    expect(sentimentKpis(rows, "positive")).toHaveLength(3);
    expect(sentimentKpis(rows, "neutral")).toHaveLength(2);
    expect(sentimentKpis(rows, "positive")[0].sub).toBe("25% del totale");
  });
  it("negative from media", () => {
    const k = negativoKpis(rows);
    expect(k[0].value).toBe("2");
    expect(k[1].value).toBe("1");
    expect(negativoKpis([])[1].sub).toBe("– delle negative");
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

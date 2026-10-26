import { describe, expect, it } from "vitest";
import { brandLine, brandRadars, brandSummary, SUMMARY_MIN } from "./brandRadar";
import { row } from "./fixtures";
import type { LensRow, Sentiment } from "./types";

const many = (n: number, o: Partial<LensRow>) => Array.from({ length: n }, () => row(o));
const themes = ["Prezzi", "Servizio", "App", "Filiali"];

describe("brandRadars", () => {
  const rows = [
    ...many(6, { pr: ["Acme"], t: ["Prezzi"], s: "negative" }),
    ...many(2, { pr: ["Acme"], t: ["Servizio"], s: "positive" }),
    ...many(2, { pr: ["Beta"], t: ["Servizio", "App"], s: "positive" }), // two themes: counts in both
    row({ pr: ["Beta"], t: [], s: "neutral" }),
  ];
  it("one radar per brand with mentions, axes ordered by total volume then name, common round scale", () => {
    const d = brandRadars(rows, ["Acme", "Beta", "Gamma"], themes, "count");
    expect(d.radars.map((r) => r.brand)).toEqual(["Acme", "Beta"]);
    expect(d.noMentions).toEqual(["Gamma"]);
    expect(d.radars[0].axes.map((a) => a.theme)).toEqual(["Prezzi", "Servizio", "App", "Filiali"]);
    // same scale for both: Acme's 6 negatives drive it
    expect(d.max).toBe(6);
    const beta = d.radars[1];
    expect(beta.total).toBe(3);
    expect(beta.untagged).toBe(1);
    expect(beta.axes.find((a) => a.theme === "App")).toMatchObject({ pos: 2, neg: 0, total: 2, posValue: 2, totalValue: 2 });
    // a theme the brand never touches is still an axis, at zero
    expect(beta.axes.find((a) => a.theme === "Prezzi")).toMatchObject({ pos: 0, neg: 0, neu: 0, total: 0 });
  });
  it("share: % of ALL the brand's mentions (a mention with two themes counts in each)", () => {
    const d = brandRadars(rows, ["Acme", "Beta"], themes, "share");
    const beta = d.radars[1];
    expect(beta.axes.find((a) => a.theme === "Servizio")!.posValue).toBeCloseTo(66.7);
    expect(beta.axes.find((a) => a.theme === "App")!.posValue).toBeCloseTo(66.7);
    expect(d.radars[0].axes[0].negValue).toBe(75);
    expect(d.radars[0].axes[0].totalValue).toBe(75);
    expect(d.max).toBe(80);
    expect(d.max).toBeLessThanOrEqual(100);
  });
  it("maxAxes keeps the biggest themes and counts the hidden ones", () => {
    const d = brandRadars(rows, ["Acme"], themes, "count", 2);
    expect(d.radars[0].axes.map((a) => a.theme)).toEqual(["Prezzi", "Servizio"]);
    expect(d.hidden).toBe(2);
  });
  it("ignores names that are not tracked brands or project themes", () => {
    const d = brandRadars([row({ pr: ["Altro", "Acme"], t: ["Ignoto"], s: "negative" })], ["Acme"], themes, "count");
    expect(d.radars[0].total).toBe(1);
    expect(d.radars[0].untagged).toBe(1);
  });
  it("no rows: no radar, every brand in noMentions, finite scale", () => {
    const d = brandRadars([], ["Acme"], themes, "share");
    expect(d.radars).toEqual([]);
    expect(d.noMentions).toEqual(["Acme"]);
    expect(Number.isFinite(d.max)).toBe(true);
  });
});

describe("brandSummary", () => {
  const radarOf = (rs: LensRow[]) => brandRadars(rs, ["Acme"], themes, "share").radars[0];
  const mk = (t: string, s: Sentiment, n: number) => many(n, { pr: ["Acme"], t: [t], s });
  it("strongest and most criticized theme among themes with ≥ SUMMARY_MIN mentions", () => {
    const r = radarOf([...mk("Prezzi", "negative", 4), ...mk("Prezzi", "positive", 1), ...mk("Servizio", "positive", 3), ...mk("Servizio", "neutral", 2),
      ...mk("App", "positive", 4)]); // App has 4 < 5: ignored
    expect(brandSummary(r)).toBe("Più forte su Servizio: 60% positive su 5 mention del brand sul tema · Più criticato su Prezzi: 80% negative su 5 mention del brand sul tema");
  });
  it("honest sentence when no theme reaches the threshold", () => {
    expect(brandSummary(radarOf(mk("Prezzi", "negative", SUMMARY_MIN - 1)))).toBe("Troppo poche mention per confrontare i temi (servono almeno 5 mention su un tema).");
  });
  it("no negative at all", () => {
    expect(brandSummary(radarOf(mk("Prezzi", "positive", 5)))).toBe("Più forte su Prezzi: 100% positive su 5 mention del brand sul tema · Nessun tema con mention negative");
  });
  it("strongest and most criticized on the same theme: the next valid theme for the criticism", () => {
    const r = radarOf([...mk("Prezzi", "positive", 3), ...mk("Prezzi", "negative", 2), ...mk("Servizio", "negative", 1), ...mk("Servizio", "neutral", 4)]);
    expect(brandSummary(r)).toBe("Più forte su Prezzi: 60% positive su 5 mention del brand sul tema · Più criticato su Servizio: 20% negative su 5 mention del brand sul tema");
  });
  it("same theme and no other criticized theme: one sentence", () => {
    const r = radarOf([...mk("Prezzi", "positive", 3), ...mk("Prezzi", "negative", 2), ...mk("Servizio", "positive", 5)]);
    // Servizio 100% positive is the strongest; Prezzi is the only criticized one: two different themes
    expect(brandSummary(r)).toBe("Più forte su Servizio: 100% positive su 5 mention del brand sul tema · Più criticato su Prezzi: 40% negative su 5 mention del brand sul tema");
    expect(brandSummary(radarOf([...mk("Prezzi", "positive", 3), ...mk("Prezzi", "negative", 2)])))
      .toBe("Su Prezzi le mention sono divise: 60% positive, 40% negative (su 5 mention del brand sul tema).");
  });
});

describe("brandLine (radar not drawable)", () => {
  it("one theme: numbers with Italian agreement", () => {
    const d = brandRadars([row({ pr: ["Acme"], t: ["Prezzi"], s: "negative" })], ["Acme"], ["Prezzi"], "count");
    expect(brandLine(d.radars[0])).toBe("Prezzi: 1 mention, 0 positive, 1 negativa");
  });
  it("no theme on the brand's mentions", () => {
    const d = brandRadars(many(2, { pr: ["Acme"] }), ["Acme"], themes, "count");
    expect(brandLine(d.radars[0])).toBe("2 mention senza tema: nessun tema da posizionare.");
  });
});

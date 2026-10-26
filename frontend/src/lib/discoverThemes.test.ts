import { describe, expect, it } from "vitest";
import type { DiscoveredThemes } from "@/api";
import {
  cleanKeywords, coverageLabel, mergeText, methodLabel, pickedDrafts, planMerge, proposalsReducer, resultText, toProposals,
} from "./discoverThemes";
import { LIMITS, editorReducer, type EditorTheme } from "./themeEditor";

const res = (over: Partial<DiscoveredThemes> = {}): DiscoveredThemes => ({
  sample: 1000, exact: false, coverage_total: 400, method: "statistical",
  themes: [
    { name: "bolletta", keywords: ["bolletta", "Bolletta", "costo", "ab", "#caro"], coverage: 300,
      subthemes: [{ name: "gas", keywords: ["gas", "metano"], coverage: 120 }] },
    { name: "assistenza", keywords: ["assistenza", "attesa"], coverage: 100, subthemes: [] },
  ],
  ...over,
});
const et = (key: string, name: string, keywords: string[] = ["x1x"], id?: string): EditorTheme => ({ key, name, keywords, ...(id ? { id } : {}) });

describe("cleanKeywords", () => {
  it("dedupes case-insensitively, drops words the editor refuses, caps the count", () => {
    expect(cleanKeywords([" bolletta ", "Bolletta", "ab", "x".repeat(LIMITS.kwMax + 1), "costo"])).toEqual(["bolletta", "costo"]);
    expect(cleanKeywords(Array.from({ length: 40 }, (_, i) => `parola${i}`))).toHaveLength(LIMITS.maxKeywords);
  });
});

describe("toProposals / reducer / pickedDrafts", () => {
  it("themes start ticked, subthemes not; keywords cleaned", () => {
    const p = toProposals(res());
    expect(p.map((t) => t.picked)).toEqual([true, true]);
    expect(p[0].keywords).toEqual(["bolletta", "costo", "#caro"]);
    expect(p[0].subthemes[0]).toMatchObject({ name: "gas", picked: false, coverage: 120 });
  });
  it("toggle, rename and remove a keyword on themes and subthemes", () => {
    let p = toProposals(res());
    p = proposalsReducer(p, { type: "toggle", i: 1 });
    p = proposalsReducer(p, { type: "rename", i: 0, name: "Bollette e costi" });
    p = proposalsReducer(p, { type: "remove_keyword", i: 0, keyword: "#caro" });
    p = proposalsReducer(p, { type: "toggle", i: 0, sub: 0 });
    p = proposalsReducer(p, { type: "remove_keyword", i: 0, sub: 0, keyword: "metano" });
    expect(pickedDrafts(p)).toEqual([
      { name: "Bollette e costi", keywords: ["bolletta", "costo"] },
      { name: "gas", keywords: ["gas"] },
    ]);
  });
  it("is deterministic and never mutates the input", () => {
    const r = res();
    const snap = JSON.stringify(r);
    expect(toProposals(r)).toEqual(toProposals(r));
    expect(JSON.stringify(r)).toBe(snap);
  });
});

describe("planMerge", () => {
  it("replaces the untouched blank starter theme", () => {
    const plan = planMerge([et("k0", "", [])], [{ name: "Prezzi", keywords: ["costo"] }]);
    expect(plan.replaceBlank).toBe(true);
    expect(plan.add).toEqual([{ name: "Prezzi", keywords: ["costo"] }]);
    const next = editorReducer([et("k0", "", [])], { type: "append", themes: plan.add, replaceBlank: true });
    expect(next).toEqual([{ key: "k0", name: "Prezzi", keywords: ["costo"] }]);
  });
  it("skips names already in the editor or ticked twice (case-insensitive, extra spaces)", () => {
    const plan = planMerge([et("k0", "Prezzi", ["costo"], "a")], [
      { name: " prezzi ", keywords: ["caro"] }, { name: "Servizio", keywords: ["attesa"] }, { name: "SERVIZIO", keywords: ["coda"] },
    ]);
    expect(plan.replaceBlank).toBe(false);
    expect(plan.add.map((d) => d.name)).toEqual(["Servizio"]);
    expect(plan.duplicates).toEqual(["prezzi", "SERVIZIO"]);
  });
  it("respects the theme limit and counts incomplete drafts", () => {
    const cur = Array.from({ length: LIMITS.maxThemes - 1 }, (_, i) => et(`k${i}`, `T${i}`));
    const plan = planMerge(cur, [{ name: "", keywords: ["abc"] }, { name: "Vuoto", keywords: [] }, { name: "A1", keywords: ["abc"] }, { name: "A2", keywords: ["abc"] }]);
    expect(plan.add.map((d) => d.name)).toEqual(["A1"]);
    expect(plan.overLimit).toBe(1);
    expect(plan.incomplete).toBe(2);
    expect(mergeText(plan)).toBe(
      "Aggiunto all'editor 1 tema: controllalo e premi «Salva temi». Oltre il limite di 20 temi, non aggiunti: 1 tema. Senza nome o senza parole chiave, non aggiunti: 2 temi.");
  });
  it("append keeps the existing keys and adds new ones after them", () => {
    const next = editorReducer([et("k0", "A"), et("k3", "B")], { type: "append", themes: [{ name: "C", keywords: ["ccc", "CCC"] }] });
    expect(next.map((t) => t.key)).toEqual(["k0", "k3", "k4"]);
    expect(next[2].keywords).toEqual(["ccc"]);
  });
});

describe("labels", () => {
  it("says the sample only when it is a sample, and always «senza AI»", () => {
    expect(methodLabel({ sample: 10000, exact: false })).toBe("Calcolato dai dati, senza AI · campione di 10.000 mention");
    expect(methodLabel({ sample: 300, exact: true })).toBe("Calcolato dai dati, senza AI");
    expect(coverageLabel(1200, false)).toBe("1.200 mention del campione");
    expect(coverageLabel(12, true)).toBe("12 mention");
  });
  it("result sentence with coverage and the empty case", () => {
    expect(resultText(res())).toBe("Trovati 2 temi: insieme coprono 400 mention del campione (40%).");
    expect(resultText(res({ themes: [] }))).toMatch(/^Non ho trovato temi ricorrenti/);
  });
});

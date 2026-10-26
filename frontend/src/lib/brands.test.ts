import { describe, expect, it } from "vitest";
import { cleanBrands, mergeBrands, parseKeywords, validateBrands, type TrackedBrand } from "./brands";

const b = (name: string, ...kw: string[]): TrackedBrand => ({ name, keywords: kw.length ? kw : [name] });

describe("parseKeywords", () => {
  it("trims, drops empties and case-insensitive duplicates", () => {
    expect(parseKeywords("Eni, eni , Enel,,")).toEqual(["Eni", "Enel"]);
  });
});
describe("mergeBrands", () => {
  it("does not duplicate names that differ only by case", () => {
    const r = mergeBrands([b("Eni")], [b("ENI"), b("Enel")]);
    expect(r.brands.map((x) => x.name)).toEqual(["Eni", "Enel"]);
    expect(r.dropped).toBe(0);
  });
  it("caps at the limit and counts dropped", () => {
    const cur = Array.from({ length: 9 }, (_, i) => b(`B${i}`));
    const r = mergeBrands(cur, [b("X1"), b("X2"), b("X3")]);
    expect(r.brands).toHaveLength(10);
    expect(r.dropped).toBe(2);
  });
});
describe("cleanBrands", () => {
  it("trims and drops empty rows", () => {
    const r = cleanBrands([{ name: " Eni ", keywords: [" eni ", ""] }, { name: "", keywords: ["x"] }, { name: "Y", keywords: [] }]);
    expect(r).toEqual([{ name: "Eni", keywords: ["eni"] }]);
  });
});
describe("validateBrands", () => {
  it("rejects more than 10 brands", () => {
    expect(validateBrands(Array.from({ length: 11 }, (_, i) => b(`B${i}`)))).toBe("Massimo 10 brand");
  });
  it("rejects duplicate names", () => {
    expect(validateBrands([b("Eni"), b("eni")])).toMatch(/doppi|duplic/i);
  });
  it("rejects missing name/keywords and >20 keywords", () => {
    expect(validateBrands([{ name: "", keywords: ["a"] }])).toBe("Ogni brand ha bisogno di un nome e di almeno una parola chiave");
    expect(validateBrands([{ name: "A", keywords: [] }])).toBe("Ogni brand ha bisogno di un nome e di almeno una parola chiave");
    expect(validateBrands([{ name: "A", keywords: Array.from({ length: 21 }, (_, i) => `k${i}`) }])).toBe("Massimo 20 parole chiave per brand");
  });
  it("accepts a valid list", () => {
    expect(validateBrands([b("Eni"), b("Enel")])).toBeNull();
  });
});

import { buildSavePayload, dropBlankRows, toBrands, toRows } from "./brands";
import type { IndexConfigData } from "@/api";

describe("save payload", () => {
  const cfg = { visibility_weights: { a: 1 }, peak_sensitivity: 2, bw_sync: { enabled: true }, weak_signal: { x: 1 }, tracked_brands: [{ name: "Old", keywords: ["old"] }] } as unknown as IndexConfigData;
  it("keeps other keys and does not mutate the input", () => {
    const before = JSON.stringify(cfg);
    const out = buildSavePayload(cfg, [{ name: "Eni", kw: "eni" }]) as unknown as Record<string, unknown>;
    expect(out.visibility_weights).toEqual({ a: 1 });
    expect(out.peak_sensitivity).toBe(2);
    expect(out.bw_sync).toEqual({ enabled: true });
    expect(out.weak_signal).toEqual({ x: 1 });
    expect(out.tracked_brands).toEqual([{ name: "Eni", keywords: ["eni"] }]);
    expect(JSON.stringify(cfg)).toBe(before);
  });
  it("drops incomplete rows and cleans keywords", () => {
    const out = buildSavePayload(cfg, [
      { name: "", kw: "a" }, { name: "Vuoto", kw: " , " }, { name: " Eni ", kw: "eni, ENI , Enel,, " },
    ]);
    expect(out.tracked_brands).toEqual([{ name: "Eni", keywords: ["eni", "Enel"] }]);
  });
  it("round-trips rows with unique ids", () => {
    const rows = toRows([{ name: "A", keywords: ["a", "b"] }, { name: "B", keywords: ["c"] }]);
    expect(rows.map((r) => r.kw)).toEqual(["a, b", "c"]);
    expect(new Set(rows.map((r) => r.id)).size).toBe(2);
    expect(toBrands(rows)).toEqual([{ name: "A", keywords: ["a", "b"] }, { name: "B", keywords: ["c"] }]);
  });
});

describe("dropBlankRows", () => {
  it("removes rows with empty name and keywords, keeps half-filled ones", () => {
    const rows = [
      { id: 1, name: "", kw: "" },
      { id: 2, name: "  ", kw: " , " },
      { id: 3, name: "Eni", kw: "" },
      { id: 4, name: "", kw: "eni" },
      { id: 5, name: "Enel", kw: "enel" },
    ];
    expect(dropBlankRows(rows).map((r) => r.id)).toEqual([3, 4, 5]);
  });
});

import { discoveredMergeText, mergeDiscovered } from "./brands";

describe("mergeDiscovered", () => {
  it("adds new names, skips case-insensitive duplicates, cleans keywords", () => {
    const m = mergeDiscovered([b("Eni")], [b("ENI"), { name: " Enel ", keywords: ["Enel", "enel", " "] }]);
    expect(m.brands).toEqual([b("Eni"), { name: "Enel", keywords: ["Enel"] }]);
    expect(m.added).toEqual(["Enel"]);
    expect(m.duplicates).toEqual(["ENI"]);
    expect(discoveredMergeText(m)).toBe("Aggiunto 1 brand all'elenco: premi «Salva» per tenerlo. Già presenti: «ENI».");
  });
  it("respects the brand limit and the keyword limit, and says what it dropped", () => {
    const cur = Array.from({ length: 9 }, (_, i) => b(`B${i}`));
    const many = Array.from({ length: 25 }, (_, i) => `kw${i}`);
    const m = mergeDiscovered(cur, [{ name: "X1", keywords: many }, b("X2"), { name: "X3", keywords: [] }]);
    expect(m.brands).toHaveLength(10);
    expect(m.brands[9].keywords).toHaveLength(20);
    expect(m.overLimit).toEqual(["X2"]);
    expect(m.empty).toEqual(["X3"]);
    expect(m.trimmed).toEqual(["X1"]);
    const t = discoveredMergeText(m);
    expect(t).toContain("Oltre il limite di 10 brand, non aggiunti: «X2».");
    expect(t).toContain("Senza parole chiave, non aggiunti: «X3».");
    expect(t).toContain("Tenute solo le prime 20 parole chiave per: «X1».");
  });
  it("never mutates the current list", () => {
    const cur = [b("Eni")];
    mergeDiscovered(cur, [b("Enel")]);
    expect(cur).toEqual([b("Eni")]);
  });
});

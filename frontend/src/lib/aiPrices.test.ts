import { describe, expect, it } from "vitest";
import type { AiPrice } from "@/api";
import { draftsToSave, listPriceText, parseRate, prefillDrafts, prefillableRows, usdToEur } from "./aiPrices";

const p = (model: string, inEur: number | null, li: number | null, lo: number | null): AiPrice =>
  ({ model, input_eur_per_mtok: inEur, output_eur_per_mtok: inEur === null ? null : inEur * 4, updated_at: null, list_input_usd_per_mtok: li, list_output_usd_per_mtok: lo });
const prices = [p("a/saved", 1, 3, 15), p("b/listed", null, 0.27, 1.1), p("c/unknown", null, null, null)];

describe("aiPrices", () => {
  it("parseRate: Italian or dot decimals, > 0 and sensible", () => {
    expect(parseRate("0,92")).toBe(0.92);
    expect(parseRate("0.92")).toBe(0.92);
    expect(parseRate("")).toBeNull();
    expect(parseRate("0")).toBeNull();
    expect(parseRate("abc")).toBeNull();
    expect(parseRate("50")).toBeNull();
  });
  it("usdToEur rounds to 4 decimals", () => {
    expect(usdToEur(0.27, 0.92)).toBe(0.2484);
    expect(usdToEur(1.1, 0.9234)).toBe(1.0157);
    expect(usdToEur(3, 1)).toBe(3);
  });
  it("only rows without a saved price and with a list price are prefilled", () => {
    expect(prefillableRows(prices).map((r) => r.model)).toEqual(["b/listed"]);
    const d = prefillDrafts(prices, {}, 0.92);
    expect(d).toEqual({ "b/listed": { input: "0,2484", output: "1,012" } });
  });
  it("prefill keeps what the owner already typed", () => {
    const d = prefillDrafts(prices, { "b/listed": { input: "0,5" } }, 0.92);
    expect(d["b/listed"]).toEqual({ input: "0,5", output: "1,012" });
  });
  it("draftsToSave: valid and changed drafts only", () => {
    expect(draftsToSave(prices, prefillDrafts(prices, {}, 0.92))).toEqual([{ model: "b/listed", input: 0.2484, output: 1.012 }]);
    expect(draftsToSave(prices, { "b/listed": { input: "0,3" } })).toEqual([]); // output missing
    expect(draftsToSave(prices, { "a/saved": { input: "1" } })).toEqual([]); // unchanged
    expect(draftsToSave(prices, { "a/saved": { input: "2" } })).toEqual([{ model: "a/saved", input: 2, output: 4 }]);
    expect(draftsToSave(prices, { "b/listed": { input: "1.500", output: "2" } })).toEqual([]); // ambiguous
  });
  it("listPriceText", () => {
    expect(listPriceText(prices[0])).toBe("3 / 15");
    expect(listPriceText(prices[2])).toBe("—");
  });
});

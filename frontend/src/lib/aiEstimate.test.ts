import { describe, expect, it } from "vitest";
import type { AiEstimate } from "@/api";
import { AI_FEATURE_LABELS, ESTIMABLE_FEATURES, capWarningText, filterParams, formatEstimate, formatEur, euroInputProblem, formatInputNumber, parseEuroInput, priceProblem, rangeParams } from "./aiEstimate";

const base: AiEstimate = {
  feature: "themes", model: "openrouter/deepseek/deepseek-chat", calls: 3, tokens_in: 10000, tokens_out_max: 2400,
  cost_eur: 0.04, priced: true, approx: false, cap_warning: false, spent_month_eur: 0, cap_eur: null,
};

describe("formatEstimate", () => {
  it("priced: calls, grouped tokens, euro with 2 decimals", () => {
    expect(formatEstimate(base)).toBe("≈ 3 chiamate · ≈ 12.400 token · ≈ 0,04 € (stima)");
  });
  it("one call is singular", () => {
    expect(formatEstimate({ ...base, calls: 1 })).toContain("≈ 1 chiamata ·");
  });
  it("a cost below one cent shows 4 decimals", () => {
    expect(formatEstimate({ ...base, cost_eur: 0.0034 })).toContain("≈ 0,0034 €");
  });
  it("no price: tokens and the missing-price sentence, never 0 €", () => {
    const s = formatEstimate({ ...base, priced: false, cost_eur: null });
    expect(s).toBe("≈ 3 chiamate · ≈ 12.400 token · costo non stimabile (manca il prezzo del modello)");
    expect(s).not.toContain("0,00");
  });
  it("approximate estimates say «stima prudente», priced or not", () => {
    expect(formatEstimate({ ...base, approx: true })).toBe("≈ 3 chiamate · ≈ 12.400 token · ≈ 0,04 € (stima prudente)");
    expect(formatEstimate({ ...base, approx: true, priced: false, cost_eur: null })).toContain("stima prudente");
  });
  it("zero calls: nothing will be spent", () => {
    expect(formatEstimate({ ...base, calls: 0, tokens_in: 0, tokens_out_max: 0, cost_eur: 0 })).toBe("Nessuna chiamata AI necessaria: non verrà speso nulla.");
  });
  it("four-digit numbers are grouped", () => {
    expect(formatEstimate({ ...base, tokens_in: 1000, tokens_out_max: 234 })).toContain("≈ 1.234 token");
  });
});

describe("formatEur", () => {
  it("2 decimals, 4 under a cent, zero stays 0,00", () => {
    expect(formatEur(12.5)).toBe("12,50 €");
    expect(formatEur(0.005)).toBe("0,0050 €");
    expect(formatEur(0)).toBe("0,00 €");
  });
});

describe("capWarningText", () => {
  it("null without a warning", () => { expect(capWarningText(base)).toBeNull(); });
  it("says how much will be spent against the cap", () => {
    const e = { ...base, cap_warning: true, cap_eur: 5, spent_month_eur: 4.98, cost_eur: 0.04 };
    expect(capWarningText(e)).toBe("Supererai il tetto mensile (5,02 € su 5,00 €)");
  });
  it("unpriced: counts only what is already spent", () => {
    const e = { ...base, cap_warning: true, cap_eur: 5, spent_month_eur: 5, priced: false, cost_eur: null };
    expect(capWarningText(e)).toBe("Supererai il tetto mensile (5,00 € su 5,00 €)");
  });
});

describe("feature labels", () => {
  // every key the backend records in the usage ledger (ai_context(...) + key_test) must have an Italian label
  const BACKEND_KEYS = ["mapping", "themes", "insight", "ask", "peak_summary", "sentiment", "sentiment_student", "age_refine", "brand_suggest",
    "reptech_model_run", "reptech_monitor", "key_test"];
  it("covers every backend feature key", () => {
    for (const k of BACKEND_KEYS) expect(AI_FEATURE_LABELS[k], k).toBeTruthy();
  });
  it("uses the wording agreed with the owner", () => {
    expect(AI_FEATURE_LABELS.themes).toBe("Temi");
    expect(AI_FEATURE_LABELS.insight).toBe("Sintesi");
    expect(AI_FEATURE_LABELS.ask).toBe("Chiedi ai dati");
    expect(AI_FEATURE_LABELS.peak_summary).toBe("Cosa si dice");
    expect(AI_FEATURE_LABELS.sentiment).toBe("Sentiment");
    expect(AI_FEATURE_LABELS.age_refine).toBe("Età (AI)");
    expect(AI_FEATURE_LABELS.brand_suggest).toBe("Suggerimento brand");
    expect(AI_FEATURE_LABELS.mapping).toBe("Mappatura colonne");
    expect(AI_FEATURE_LABELS.reptech_model_run).toBe("RepTech: esegui modello");
    expect(AI_FEATURE_LABELS.reptech_monitor).toBe("RepTech: monitoraggio");
    expect(AI_FEATURE_LABELS.key_test).toBe("Prova chiave");
  });
  it("every estimable feature is one of the labelled keys and key_test is not estimable", () => {
    for (const k of ESTIMABLE_FEATURES) expect(AI_FEATURE_LABELS[k]).toBeTruthy();
    expect(ESTIMABLE_FEATURES).not.toContain("key_test");
    expect(ESTIMABLE_FEATURES.length).toBe(11);
  });
});

describe("params helpers", () => {
  it("filterParams keeps only the filters the real call sends", () => {
    expect(filterParams({ from: "2026-01-01", channel: "x", brand: "Eni", exclude_spam: false })).toEqual({
      from: "2026-01-01", channel: "x", brand: "Eni", exclude_spam: false,
    });
    expect(filterParams({})).toEqual({});
  });
  it("rangeParams: only from/to/channel (what generateInsight sends)", () => {
    expect(rangeParams({ from: "a", to: "b", channel: "c", brand: "Eni", exclude_spam: false })).toEqual({ from: "a", to: "b", channel: "c" });
  });
});

describe("parseEuroInput", () => {
  it("empty means «none»; comma or dot decimals; invalid values are rejected", () => {
    expect(parseEuroInput("")).toBeNull();
    expect(parseEuroInput("  ")).toBeNull();
    expect(parseEuroInput("12,5")).toBe(12.5);
    expect(parseEuroInput("0.3")).toBe(0.3);
    expect(parseEuroInput("0")).toBe(0);
    expect(parseEuroInput("-1")).toBeUndefined();
    expect(parseEuroInput("abc")).toBeUndefined();
    expect(parseEuroInput("1e999")).toBeUndefined();
  });
});

describe("Italian number round trip", () => {
  it("inputs are shown without thousands grouping and parse back to the same value", () => {
    for (const n of [0.0005, 1000, 1500.5, 3, 15]) {
      const shown = formatInputNumber(n);
      expect(shown).not.toContain(".");
      expect(parseEuroInput(shown)).toBe(n);
    }
    expect(formatInputNumber(1000)).toBe("1000");
    expect(formatInputNumber(1500.5)).toBe("1500,5");
  });
  it("an ambiguous «1.500» is rejected with a hint, never read as 1,5", () => {
    expect(parseEuroInput("1.500")).toBeUndefined();
    expect(euroInputProblem("1.500")).toBe("Usa la virgola per i decimali");
    expect(parseEuroInput("1.000,5")).toBeUndefined();
  });
  it("a single dot decimal is accepted unless it has exactly 3 digits after it", () => {
    expect(parseEuroInput("0.5")).toBe(0.5);
    expect(parseEuroInput("12.25")).toBe(12.25);
    expect(parseEuroInput("0.0005")).toBe(0.0005);
    expect(euroInputProblem("0.5")).toBeNull();
    expect(euroInputProblem("")).toBeNull();
  });
  it("priceProblem mirrors the server bounds 0..1000", () => {
    expect(priceProblem("1000")).toBeNull();
    expect(priceProblem("1000,01")).toBe("Il prezzo deve essere tra 0 e 1000 € per milione di token.");
    expect(priceProblem("abc")).toBeTruthy();
    expect(priceProblem("")).toBe("Compila il prezzo con un numero (es. 0,30).");
  });
});
describe("formatEur tiny amounts", () => {
  it("under 0,00005 shows «< 0,0001 €»", () => {
    expect(formatEur(0.00004)).toBe("< 0,0001 €");
    expect(formatEur(0.00005)).toBe("0,0001 €");
  });
});

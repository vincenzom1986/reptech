import { describe, it, expect } from "vitest";
import { fieldCoverage, reviewHintText } from "./coverage";

describe("fieldCoverage", () => {
  it("flags which recommended fields are covered by a mapping", () => {
    const cov = fieldCoverage({ colA: "text", colB: "channel" });
    const byField = Object.fromEntries(cov.map((c) => [c.field, c.covered]));
    expect(byField["text"]).toBe(true);
    expect(byField["channel"]).toBe(true);
    expect(byField["published_at"]).toBe(false);
    expect(byField["author_handle"]).toBe(false);
    expect(byField["sentiment"]).toBe(false);
    expect(cov).toHaveLength(5);
  });
});

describe("reviewHintText", () => {
  it("singolare: nomina l'unico campo mancante", () => {
    const s = reviewHintText(["canale"]);
    expect(s).toContain("Manca 1 campo chiave: canale.");
    expect(s).toContain('colonna "Campo canonico"');
    expect(s).not.toContain("Mancano");
  });

  it("plurale: conteggio + elenco nell'ordine dato", () => {
    const s = reviewHintText(["canale", "sentiment"]);
    expect(s).toContain("Mancano 2 campi chiave: canale, sentiment.");
    expect(s.startsWith("Mancano 2")).toBe(true);
  });
});

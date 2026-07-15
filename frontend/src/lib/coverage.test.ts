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

  it("resta vuoto senza campi mancanti", () => {
    expect(reviewHintText([])).toBe("");
    expect(reviewHintText([], { urlMapped: true })).toBe("");
  });

  it("rassicura sul sentiment: si calcola dopo l'import", () => {
    const s = reviewHintText(["sentiment"]);
    expect(s).toContain("sentiment");
    expect(s).toContain("dopo l'import");
    expect(s).toContain("Calcola sentiment mancante");
  });

  it("rassicura sul canale solo se l'URL è mappato", () => {
    expect(reviewHintText(["canale"], { urlMapped: true })).toContain("URL");
    expect(reviewHintText(["canale"], { urlMapped: false })).not.toContain("URL");
    expect(reviewHintText(["canale"])).not.toContain("URL");
  });

  it("non promette il canale da URL se il canale non manca", () => {
    expect(reviewHintText(["testo"], { urlMapped: true })).not.toContain("URL");
  });

  it("i chiamanti senza opts continuano a funzionare", () => {
    expect(reviewHintText(["testo"])).toContain("Manca 1 campo chiave");
  });
});

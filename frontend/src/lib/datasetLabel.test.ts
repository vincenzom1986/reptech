import { describe, expect, it } from "vitest";
import { datasetLabel, datasetRowsLabel } from "./datasetLabel";

describe("datasetLabel", () => {
  it("turns a Brandwatch pull name into a readable period", () => {
    expect(datasetLabel("brandwatch:2003958602:2026-10-01:2026-10-20", "brandwatch")).toBe("Brandwatch · 1–20 ott 2026");
  });
  it("shows both months when the period crosses a month", () => {
    expect(datasetLabel("brandwatch:1:2026-09-28:2026-10-03", "brandwatch")).toBe("Brandwatch · 28 set – 3 ott 2026");
  });
  it("shows a single day once", () => {
    expect(datasetLabel("brandwatch:1:2026-10-05:2026-10-05", "brandwatch")).toBe("Brandwatch · 5 ott 2026");
  });
  it("leaves every other name untouched", () => {
    expect(datasetLabel("mentions (5).xlsx", null)).toBe("mentions (5).xlsx");
    expect(datasetLabel("rss: Feed Borsa", "rss")).toBe("rss: Feed Borsa");
  });
  it("ignores a malformed Brandwatch name", () => {
    expect(datasetLabel("brandwatch:abc", "brandwatch")).toBe("brandwatch:abc");
  });
});

describe("datasetRowsLabel", () => {
  it("shows a single number when nothing was skipped", () => {
    expect(datasetRowsLabel(1234, 1234)).toBe("1.234 righe");
  });
  it("shows imported over total when some rows were skipped", () => {
    expect(datasetRowsLabel(90, 100)).toBe("90 di 100 righe");
  });
  it("says so plainly when the dataset is empty", () => {
    expect(datasetRowsLabel(0, 0)).toBe("nessuna riga importata");
  });
});

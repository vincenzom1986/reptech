import { expect, test } from "vitest";
import { indexPeakCaption } from "./indexPeak";

test("visibility caption: driver tradotto + tema", () => {
  expect(indexPeakCaption({ date: "2026-05-01", driver: "reach", theme: "Energia" }, "visibility"))
    .toBe("Picco 01/05 · trainato da reach · Energia");
});

test("visibility caption: amplification → condivisioni, senza tema", () => {
  expect(indexPeakCaption({ date: "2026-05-02", driver: "amplification", theme: null }, "visibility"))
    .toBe("Picco 02/05 · trainato da condivisioni");
});

test("reputational caption: driver tradotto", () => {
  expect(indexPeakCaption({ date: "2026-03-09", driver: "negative", theme: null }, "reputational"))
    .toBe("Giorno critico 09/03 · sentiment negativo");
});

test("peak null → caption null", () => {
  expect(indexPeakCaption(null, "visibility")).toBeNull();
});

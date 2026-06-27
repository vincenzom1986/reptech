import { expect, test } from "vitest";
import { indexExtremeTip, indexPeakCaption } from "./indexPeak";

test("caption visibility", () => {
  expect(indexPeakCaption({ date: "2026-05-01", driver: "reach", theme: "Energia" }, "visibility"))
    .toBe("Picco 01/05 · trainato da reach · Energia");
});

test("caption reputational", () => {
  expect(indexPeakCaption({ date: "2026-03-09", driver: "negative", theme: null }, "reputational"))
    .toBe("Giorno critico 09/03 · sentiment negativo");
});

test("caption null", () => { expect(indexPeakCaption(null, "visibility")).toBeNull(); });

test("tip visibility amplification", () => {
  expect(indexExtremeTip({ date: "2026-05-02", driver: "amplification", theme: "X" }, "visibility"))
    .toBe("trainato da condivisioni · X");
});

test("tip reputational no theme", () => {
  expect(indexExtremeTip({ date: "2026-05-02", driver: "positive", theme: null }, "reputational"))
    .toBe("sentiment positivo");
});

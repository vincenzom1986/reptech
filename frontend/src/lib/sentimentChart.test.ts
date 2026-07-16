import { expect, test } from "vitest";
import { stackedTotalAt } from "./sentimentChart";
import type { SentimentWeekPoint } from "@/api";

const DATA: SentimentWeekPoint[] = [
  { week_start: "2026-05-11", positive: 197, neutral: 2334, negative: 265 },
  { week_start: "2026-06-01", positive: 352, neutral: 3747, negative: 152 },
];

test("stackedTotalAt torna il totale impilato (pos+neu+neg) della settimana", () => {
  // In uno stacked chart la linea di una serie sta al CUMULATIVO, non al valore
  // grezzo: il marcatore va sull'inviluppo (il totale) per cavalcare il trend.
  expect(stackedTotalAt(DATA, "2026-05-11")).toBe(2796);
  expect(stackedTotalAt(DATA, "2026-06-01")).toBe(4251);
});

test("stackedTotalAt torna 0 per una settimana assente (marcatore a terra, non NaN)", () => {
  expect(stackedTotalAt(DATA, "2020-01-01")).toBe(0);
  expect(stackedTotalAt([], "2026-05-11")).toBe(0);
});

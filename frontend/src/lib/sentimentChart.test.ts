import { expect, test } from "vitest";
import { stackedLineY } from "./sentimentChart";
import type { SentimentWeekPoint } from "@/api";

const DATA: SentimentWeekPoint[] = [
  { week_start: "2026-05-11", positive: 197, neutral: 2334, negative: 265 },
  { week_start: "2026-06-01", positive: 352, neutral: 3747, negative: 152 },
];

test("positive sta sulla sua linea (serie in basso) = valore positivi", () => {
  // Il dot verde deve poggiare sul trend verde (basso), non sull'inviluppo.
  expect(stackedLineY(DATA, "2026-06-01", "positive")).toBe(352);
  expect(stackedLineY(DATA, "2026-05-11", "positive")).toBe(197);
});

test("negative sta sulla sua linea (serie in cima) = totale impilato", () => {
  // Il dot rosso e' la serie in cima → la sua linea sta al totale pos+neu+neg.
  expect(stackedLineY(DATA, "2026-05-11", "negative")).toBe(2796);
  expect(stackedLineY(DATA, "2026-06-01", "negative")).toBe(4251);
});

test("settimana assente o dati vuoti → 0 (marcatore a terra, non NaN)", () => {
  expect(stackedLineY(DATA, "2020-01-01", "positive")).toBe(0);
  expect(stackedLineY([], "2026-05-11", "negative")).toBe(0);
});

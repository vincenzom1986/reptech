import { test, expect } from "vitest";
import { weekRange } from "./weekRange";

test("weekRange returns 7-day window from week_start", () => {
  const r = weekRange("2026-01-05");
  expect(r.from).toBe("2026-01-05");
  expect(r.to).toBe("2026-01-11");
});

test("weekRange month boundary", () => {
  const r = weekRange("2026-01-26");
  expect(r.from).toBe("2026-01-26");
  expect(r.to).toBe("2026-02-01");
});

test("toggle: applying same week clears filter", () => {
  const filters = { from: "2026-01-05", to: "2026-01-11" };
  const { from, to } = weekRange("2026-01-05");
  const isActive = filters.from === from && filters.to === to;
  expect(isActive).toBe(true);
  const newFilters = isActive ? { from: undefined, to: undefined } : { from, to };
  expect(newFilters.from).toBeUndefined();
});

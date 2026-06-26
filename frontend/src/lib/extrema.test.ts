import { expect, test } from "vitest";
import { minMax } from "./extrema";

test("minMax finds max and min by value with their labels", () => {
  const pts = [
    { week_start: "2026-05-04", volume: 3 },
    { week_start: "2026-05-11", volume: 9 },
    { week_start: "2026-05-18", volume: 1 },
  ];
  const r = minMax(pts, "volume", "week_start");
  expect(r.max).toEqual({ label: "2026-05-11", value: 9 });
  expect(r.min).toEqual({ label: "2026-05-18", value: 1 });
});

test("min is the smallest value, first occurrence wins on ties", () => {
  const pts = [{ d: "a", v: 5 }, { d: "b", v: 2 }, { d: "c", v: 8 }];
  const r = minMax(pts, "v", "d");
  expect(r.max).toEqual({ label: "c", value: 8 });
  expect(r.min).toEqual({ label: "b", value: 2 });
});

test("empty array yields nulls", () => {
  expect(minMax([], "v" as never, "d" as never)).toEqual({ max: null, min: null });
});

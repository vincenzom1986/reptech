import { expect, test } from "vitest";
import { pct } from "./pct";

test("pct returns rounded integer percentage with % suffix", () => {
  expect(pct(12079, 57433)).toBe("21%"); // 21.03% → 21%
  expect(pct(1, 2)).toBe("50%");
  expect(pct(2, 3)).toBe("67%"); // 66.6% → 67%
});

test("pct returns 0% when total is zero or negative", () => {
  expect(pct(0, 0)).toBe("0%");
  expect(pct(5, 0)).toBe("0%");
});

import { test, expect } from "vitest";
import { formatDelta, deltaTone } from "./momentumFormat";

test("formatDelta count vs share vs null", () => {
  expect(formatDelta("count", 12.3)).toBe("+12,3%");
  expect(formatDelta("count", -5)).toBe("-5%");
  expect(formatDelta("share", 3.2)).toBe("+3,2 pp");
  expect(formatDelta("count", null)).toBe("—");
});

test("deltaTone: up-is-good tranne negative_pct", () => {
  expect(deltaTone("mentions", 10)).toBe("pos");
  expect(deltaTone("mentions", -10)).toBe("neg");
  expect(deltaTone("negative_pct", 5)).toBe("neg");   // più negativi = male
  expect(deltaTone("negative_pct", -5)).toBe("pos");
  expect(deltaTone("mentions", null)).toBe("neutral");
  expect(deltaTone("mentions", 0)).toBe("neutral");
});

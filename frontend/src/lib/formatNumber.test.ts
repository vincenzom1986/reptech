import { expect, test } from "vitest";
import { formatIndex, formatInt, formatKpi, formatPct } from "./formatNumber";

test("formatInt uses the Italian thousands separator", () => {
  expect(formatInt(75322)).toBe("75.322");
  expect(formatInt(999)).toBe("999");
  expect(formatInt(1234567.6)).toBe("1.234.568");
});

test("formatPct keeps one decimal and handles an empty total", () => {
  expect(formatPct(12079, 57433)).toBe("21,0%");
  expect(formatPct(2, 3)).toBe("66,7%");
  expect(formatPct(5, 0)).toBe("0,0%");
});

test("formatIndex always shows one decimal", () => {
  expect(formatIndex(41)).toBe("41,0");
  expect(formatIndex(-25.24)).toBe("-25,2");
});

test("formatKpi is compact only above ten thousand", () => {
  expect(formatKpi(9999)).toBe("9.999"); // il separatore c'è anche a 4 cifre (useGrouping "always")
  expect(formatKpi(12345)).toBe("12,3 K");
  expect(formatKpi(75322)).toBe("75,3 K");
  expect(formatKpi(2_450_000)).toBe("2,5 M");
});

test("formatInt groups four-digit numbers too, so 3.703 and 13.724 look alike", () => {
  expect(formatInt(3703)).toBe("3.703");
  expect(formatInt(13724)).toBe("13.724");
});

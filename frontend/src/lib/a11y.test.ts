import { expect, test } from "vitest";
import { chartRows, formatCell } from "./a11y";

test("chartRows", () => {
  const rows = chartRows([{ label: "gen 2026", posts: 1234, score: -0.456 }, { label: "feb 2026", posts: null }], "label",
    [{ key: "posts", name: "Post" }, { key: "score", name: "Score" }]);
  expect(rows).toEqual([["gen 2026", "1234", "-0,46"], ["feb 2026", "—", "—"]]);
  expect(formatCell(12500)).toBe("12.500");
  expect(formatCell(Number.NaN)).toBe("—");
});

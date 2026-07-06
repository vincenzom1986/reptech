import { expect, test } from "vitest";
import { nextProjectIdAfterRefresh } from "./appState";

test("keeps the selected project when it still exists", () => {
  expect(nextProjectIdAfterRefresh(2, [{ id: 1 }, { id: 2 }])).toBe(2);
});

test("selects the first project when none is selected", () => {
  expect(nextProjectIdAfterRefresh(null, [{ id: 50 }])).toBe(50);
});

test("falls back to the first project when the selected one disappeared", () => {
  expect(nextProjectIdAfterRefresh(99, [{ id: 50 }, { id: 51 }])).toBe(50);
});

test("returns null when there are no projects", () => {
  expect(nextProjectIdAfterRefresh(null, [])).toBeNull();
});

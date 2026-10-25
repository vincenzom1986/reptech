import { expect, it, vi } from "vitest";
import { rememberFocus } from "./focusRestore";

it("restores focus to the element that had it", () => {
  const prev = { focus: vi.fn() };
  const restore = rememberFocus({ activeElement: prev } as unknown as Document);
  restore();
  expect(prev.focus).toHaveBeenCalledTimes(1);
});
it("does nothing when there was no focusable element", () => {
  expect(() => rememberFocus({ activeElement: null } as unknown as Document)()).not.toThrow();
});

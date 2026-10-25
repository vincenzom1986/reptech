import { describe, expect, it } from "vitest";
import { LENS_REBUILD_POLL_MS, LENS_REBUILD_MAX_MS, lensRebuildDecision, staleThemeFilter, untaggedNoticeText } from "./themesState";

describe("staleThemeFilter", () => {
  const f = (theme: string) => ({ theme } as never);
  it("true when the selected theme no longer exists", () => expect(staleThemeFilter(f("Vecchio"), ["Prezzi"], false)).toBe(true));
  it("false when it exists, when none selected", () => {
    expect(staleThemeFilter(f("Prezzi"), ["Prezzi"], false)).toBe(false);
    expect(staleThemeFilter(f(""), ["Prezzi"], false)).toBe(false);
  });
  it("never resets while the themes are rebuilding", () => expect(staleThemeFilter(f("Vecchio"), [], true)).toBe(false));
});

describe("lensRebuildDecision", () => {
  it("polls while rebuilding and under the cap", () => expect(lensRebuildDecision(true, 0)).toEqual({ poll: true, delayMs: LENS_REBUILD_POLL_MS }));
  it("stops when not rebuilding", () => expect(lensRebuildDecision(false, 0).poll).toBe(false));
  it("stops at the cap", () => expect(lensRebuildDecision(true, LENS_REBUILD_MAX_MS).poll).toBe(false));
});

describe("untaggedNoticeText", () => {
  it("rebuilding: no percentage", () => expect(untaggedNoticeText(true, 100, 5)).toBe("Sto applicando i temi alle mention…"));
  it("normal: percentage", () => expect(untaggedNoticeText(false, 40, 5)).toContain("40%"));
});

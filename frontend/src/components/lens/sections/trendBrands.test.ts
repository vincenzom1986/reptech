import { describe, expect, it } from "vitest";
import type { LensRow } from "@/lib/lens/types";
import { brandsCardState } from "./trendBrands";

const row = (pr: string[]) => ({ pr }) as unknown as LensRow;

describe("brandsCardState", () => {
  it("none when no brand is configured", () => {
    expect(brandsCardState([], [row(["A"])])).toBe("none");
  });
  it("nomatch when brands exist but no row mentions any", () => {
    expect(brandsCardState(["A"], [row([]), row([])])).toBe("nomatch");
    expect(brandsCardState(["A"], [])).toBe("nomatch");
  });
  it("ready when at least one row has a brand", () => {
    expect(brandsCardState(["A"], [row([]), row(["A"])])).toBe("ready");
  });
});

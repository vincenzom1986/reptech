import { describe, it, expect } from "vitest";
import { sortByFocus, weakSignals, weakSignalLabel } from "./themesView";
import type { Theme } from "@/api";

function mk(p: Partial<Theme>): Theme {
  return {
    id: "x", name: "X", description: "", volume: 0, share: 0,
    sentiment: { pos: 0, neu: 0, neg: 0 }, sentiment_score: 0, delta_volume_pct: null,
    trend: [], reach_sum: 0, engagement_avg: 0, top_channel: null,
    weak_signal: { is: false, reasons: [] }, ...p,
  };
}

describe("themesView", () => {
  it("weakSignals keeps only flagged themes", () => {
    const a = mk({ id: "a", weak_signal: { is: true, reasons: ["emerging"] } });
    const b = mk({ id: "b" });
    expect(weakSignals([a, b]).map((t) => t.id)).toEqual(["a"]);
  });

  it("emergent focus ranks a positive fast-growing theme first", () => {
    const grow = mk({ id: "grow", delta_volume_pct: 200, sentiment_score: 1, volume: 3 });
    const flat = mk({ id: "flat", delta_volume_pct: 0, volume: 50 });
    expect(sortByFocus([flat, grow], "emergent").map((t) => t.id)).toEqual(["grow", "flat"]);
  });

  it("emergent focus ranks new-from-zero emerging theme above a growing theme", () => {
    const newFromZero = mk({
      id: "new",
      delta_volume_pct: null,
      volume: 5,
      weak_signal: { is: true, reasons: ["emerging"] },
    });
    const growing = mk({ id: "grow", delta_volume_pct: 80, volume: 10 });
    expect(sortByFocus([growing, newFromZero], "emergent").map((t) => t.id)).toEqual(["new", "grow"]);
  });

  it("brand focus ranks the very_negative theme first", () => {
    const neg = mk({ id: "neg", weak_signal: { is: true, reasons: ["very_negative"] }, sentiment: { pos: 0, neu: 0, neg: 9 } });
    const grow = mk({ id: "grow", delta_volume_pct: 300, weak_signal: { is: true, reasons: ["emerging"] } });
    expect(sortByFocus([grow, neg], "brand").map((t) => t.id)).toEqual(["neg", "grow"]);
  });

  it("labels reasons in Italian", () => {
    expect(weakSignalLabel("emerging")).toBe("Tema emergente");
    expect(weakSignalLabel("very_negative")).toBe("Molto negativo");
    expect(weakSignalLabel("unknown")).toBe("unknown");
  });
});

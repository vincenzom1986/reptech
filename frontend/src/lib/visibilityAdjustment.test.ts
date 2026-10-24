import { describe, expect, it } from "vitest";
import { visibilityAdjustmentNote } from "./visibilityAdjustment";

describe("visibilityAdjustmentNote", () => {
  it("explains the redistribution with the reach coverage", () => {
    expect(visibilityAdjustmentNote({ reach_coverage: 0.032, reach_weight_redistributed: true, effective_weights: {} }))
      .toBe("Reach presente solo nel 3% dei post: il suo peso è stato ridistribuito sulle altre componenti.");
  });

  it("says 'meno dell'1%' instead of 0% when a few posts have reach", () => {
    expect(visibilityAdjustmentNote({ reach_coverage: 0.004, reach_weight_redistributed: true, effective_weights: {} }))
      .toContain("meno dell'1%");
  });

  it("says the reach is missing everywhere when coverage is zero", () => {
    expect(visibilityAdjustmentNote({ reach_coverage: 0, reach_weight_redistributed: true, effective_weights: {} }))
      .toBe("Reach assente in tutti i post: il suo peso è stato ridistribuito sulle altre componenti.");
  });

  it("says nothing when the weights were not changed or the field is missing", () => {
    expect(visibilityAdjustmentNote({ reach_coverage: 0.4, reach_weight_redistributed: false, effective_weights: {} })).toBeNull();
    expect(visibilityAdjustmentNote(undefined)).toBeNull();
  });
});

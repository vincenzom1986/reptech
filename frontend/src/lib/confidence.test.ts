import { describe, it, expect } from "vitest";
import { confidenceTone } from "./confidence";

describe("confidenceTone", () => {
  it("maps confidence to label+tone", () => {
    expect(confidenceTone(0.9)).toEqual({ label: "alta", tone: "high" });
    expect(confidenceTone(0.6)).toEqual({ label: "media", tone: "mid" });
    expect(confidenceTone(0.2)).toEqual({ label: "bassa", tone: "low" });
    expect(confidenceTone(0)).toEqual({ label: "bassa", tone: "low" });
  });
});

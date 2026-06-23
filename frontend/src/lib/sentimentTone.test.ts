import { describe, it, expect } from "vitest";
import { sentimentTone } from "./sentimentTone";

describe("sentimentTone", () => {
  it("buckets sentiment with the _bucket_sentiment thresholds", () => {
    expect(sentimentTone(0.5)).toEqual({ label: "Positivo", tone: "pos" });
    expect(sentimentTone(-0.5)).toEqual({ label: "Negativo", tone: "neg" });
    expect(sentimentTone(0)).toEqual({ label: "Neutro", tone: "neu" });
    expect(sentimentTone(null)).toEqual({ label: "n/d", tone: "na" });
  });
});

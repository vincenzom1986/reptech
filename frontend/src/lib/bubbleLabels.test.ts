import { describe, expect, it } from "vitest";
import { boxesOverlap, estimateTextWidth, pickLabelPosition, sentimentDomain, truncateLabel } from "./bubbleLabels";

describe("truncateLabel", () => {
  it("keeps short names and shortens long ones with an ellipsis", () => {
    expect(truncateLabel("Calcio", 22)).toBe("Calcio");
    expect(truncateLabel("Problemi sociali e gioco patologico", 22)).toBe("Problemi sociali e gio…");
    expect(truncateLabel("Problemi sociali e gioco patologico", 22)).toHaveLength(23);
  });
});

describe("estimateTextWidth", () => {
  it("grows with the length of the text and the font size", () => {
    expect(estimateTextWidth("abcdef", 11)).toBeGreaterThan(estimateTextWidth("abc", 11));
    expect(estimateTextWidth("abc", 14)).toBeGreaterThan(estimateTextWidth("abc", 11));
  });
});

describe("boxesOverlap", () => {
  const a = { left: 0, right: 50, top: 0, bottom: 12 };
  it("detects overlapping and separated boxes", () => {
    expect(boxesOverlap(a, { left: 40, right: 90, top: 4, bottom: 16 })).toBe(true);
    expect(boxesOverlap(a, { left: 60, right: 90, top: 0, bottom: 12 })).toBe(false);
    expect(boxesOverlap(a, { left: 0, right: 50, top: 30, bottom: 42 })).toBe(false);
  });
});

describe("pickLabelPosition", () => {
  it("puts the label above the bubble when free", () => {
    const p = pickLabelPosition([], 100, 100, "Tema", 11);
    expect(p).not.toBeNull();
    expect(p!.y).toBeLessThan(100);
  });
  it("falls back below the bubble when above is taken", () => {
    const first = pickLabelPosition([], 100, 100, "Tema A", 11)!;
    const second = pickLabelPosition([first.box], 100, 100, "Tema B", 11);
    expect(second).not.toBeNull();
    expect(second!.y).toBeGreaterThan(100);
  });
  it("skips the label when both positions collide", () => {
    const above = pickLabelPosition([], 100, 100, "Tema A", 11)!;
    const below = pickLabelPosition([above.box], 100, 100, "Tema B", 11)!;
    expect(pickLabelPosition([above.box, below.box], 100, 100, "Tema C", 11)).toBeNull();
  });
  it("never returns a box that overlaps the ones already placed", () => {
    const placed: ReturnType<typeof pickLabelPosition>[] = [];
    const boxes = [] as { left: number; right: number; top: number; bottom: number }[];
    for (let i = 0; i < 8; i++) {
      const p = pickLabelPosition(boxes, 100 + i * 12, 100, "Transizione Ecologica", 11);
      placed.push(p);
      if (p) boxes.push(p.box);
    }
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      expect(boxesOverlap(boxes[i], boxes[j], 0)).toBe(false);
    }
  });
});

describe("sentimentDomain", () => {
  it("always includes zero and keeps a minimum span", () => {
    const [lo, hi] = sentimentDomain([0.02, 0.05, -0.01]);
    expect(lo).toBeLessThan(0);
    expect(hi).toBeGreaterThan(0.05);
    expect(hi - lo).toBeGreaterThanOrEqual(0.4);
  });
  it("is clamped to [-1, 1] and widens with spread data", () => {
    const [lo, hi] = sentimentDomain([-0.9, 0.95]);
    expect(lo).toBeGreaterThanOrEqual(-1);
    expect(hi).toBeLessThanOrEqual(1);
    expect(hi - lo).toBeGreaterThan(1.5);
  });
  it("handles an empty list", () => {
    expect(sentimentDomain([])).toEqual([-1, 1]);
  });
});

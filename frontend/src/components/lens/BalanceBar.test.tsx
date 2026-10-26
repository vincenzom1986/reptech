import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BalanceBar, MIN_SEGMENT_WIDTH, SEGMENT_GAP_PX, balanceDeltas, balanceSegments, layoutSegments, pctLabel, segmentMinPx } from "./BalanceBar";

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

describe("balanceSegments", () => {
  it("order is Negativo · Neutro · Positivo", () => {
    expect(balanceSegments({ positive: 1, neutral: 1, negative: 1 }).map((s) => s.s)).toEqual(["negative", "neutral", "positive"]);
  });
  it("percentages always add up to 100", () => {
    for (const c of [
      { positive: 1, neutral: 1, negative: 1 },
      { positive: 643, neutral: 14155, negative: 3826 },
      { positive: 2, neutral: 1, negative: 0 },
      { positive: 1, neutral: 997, negative: 2 },
    ]) expect(sum(balanceSegments(c).map((s) => s.pct))).toBe(100);
  });
  it("matches the real numbers of the spec example (21 · 76 · 3)", () => {
    const seg = balanceSegments({ positive: 643, neutral: 14155, negative: 3826 });
    expect(seg.map((s) => s.pct)).toEqual([21, 76, 3]);
  });
  it("a segment > 0 is never thinner than the minimum, widths add up to 100", () => {
    const seg = balanceSegments({ positive: 1, neutral: 9998, negative: 1 });
    expect(seg[0].width).toBeGreaterThanOrEqual(MIN_SEGMENT_WIDTH);
    expect(seg[2].width).toBeGreaterThanOrEqual(MIN_SEGMENT_WIDTH);
    expect(sum(seg.map((s) => s.width))).toBeCloseTo(100, 6);
  });
  it("a segment at 0 has no width", () => {
    const seg = balanceSegments({ positive: 0, neutral: 5, negative: 5 });
    expect(seg[2]).toMatchObject({ count: 0, pct: 0, width: 0 });
    expect(seg[0].width).toBeCloseTo(50, 6);
  });
  it("all zero: no crash, everything 0", () => {
    const seg = balanceSegments({ positive: 0, neutral: 0, negative: 0 });
    expect(seg.map((s) => [s.pct, s.width])).toEqual([[0, 0], [0, 0], [0, 0]]);
  });
});

describe("BalanceBar", () => {
  const counts = { positive: 643, neutral: 14155, negative: 3826 };
  it("toggle mode: three real buttons with aria-pressed and a rich name", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={counts} selected="negative" onSelect={() => {}} />);
    expect((h.match(/<button type="button"/g) ?? []).length).toBe(3);
    expect(h).toContain('aria-pressed="true"');
    expect((h.match(/aria-pressed="false"/g) ?? []).length).toBe(2);
    expect(h).toContain('aria-label="Negativo: 3.826 mention, 21%"');
    expect(h).toContain("14.155");
    expect(h).not.toContain('role="button"');
  });
  it("link mode: no aria-pressed, the name says where it goes", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={counts} onSelect={() => {}} />);
    expect(h).not.toContain("aria-pressed");
    expect(h).toContain('aria-label="Positivo: 643 mention, 3%. Apri Sentiment"');
  });
  it("all zero renders without crashing", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={{ positive: 0, neutral: 0, negative: 0 }} onSelect={() => {}} />);
    expect(h).toContain("Negativo: 0 mention, 0%");
  });
});

describe("pctLabel", () => {
  it("«<1%» for a segment with mention that rounds to 0; the whole percentages still add up to 100", () => {
    const seg = balanceSegments({ positive: 1, neutral: 997, negative: 2 });
    expect(seg.map(pctLabel)).toEqual(["<1%", "100%", "<1%"]);
    expect(sum(seg.map((x) => x.pct))).toBe(100);
  });
  it("a real 0 stays «0%»", () => {
    expect(pctLabel(balanceSegments({ positive: 0, neutral: 3, negative: 1 })[2])).toBe("0%");
  });
});

describe("balanceDeltas", () => {
  const cur = { positive: 5, neutral: 10, negative: 3 };
  it("null without a previous window", () => {
    expect(balanceDeltas(cur, null)).toEqual({ negative: null, neutral: null, positive: null });
  });
  it("Negativo is inverted: fewer is good; Positivo is not; Neutro is neither (grey)", () => {
    const d = balanceDeltas(cur, { positive: 7, neutral: 10, negative: 6 });
    expect(d.negative).toEqual({ text: "▼ 3", tone: "up" });
    expect(d.positive).toEqual({ text: "▼ 2", tone: "down" });
    expect(d.neutral).toEqual({ text: "= ", tone: "flat" });
    expect(balanceDeltas({ ...cur, negative: 9 }, { positive: 5, neutral: 10, negative: 6 }).negative?.tone).toBe("down");
    expect(balanceDeltas(cur, { positive: 5, neutral: 4, negative: 3 }).neutral).toEqual({ text: "▲ 6", tone: "flat" });
    expect(balanceDeltas(cur, { positive: 5, neutral: 14, negative: 3 }).neutral).toEqual({ text: "▼ 4", tone: "flat" });
  });
});

describe("segment layout (mirror of the CSS flex rule)", () => {
  // conservative text widths: 0.62 em per character, 10px padding + 2px border on each side
  const need = (text: string, fontPx: number) => text.length * 0.62 * fontPx + 24;
  const counts = { negative: 14_000, neutral: 960_000, positive: 26_000 }; // 1,4% · 96% · 2,6%, numbers up to 6 digits
  for (const container of [480, 700, 1100]) {
    it(`${container}px: every segment fits its own text and the three never overflow the bar`, () => {
      const segs = balanceSegments(counts);
      const w = layoutSegments(container, segs);
      expect(sum(w) + 2 * SEGMENT_GAP_PX).toBeLessThanOrEqual(container + 0.01);
      segs.forEach((seg, i) => {
        const lines = [need("Negativo", 12), need("960.000", 18), need(pctLabel(seg), 12), need("▲ 960.000", 11.5)];
        expect(w[i]).toBeGreaterThanOrEqual(Math.max(...lines));
        expect(w[i]).toBeGreaterThanOrEqual(segmentMinPx(container) - 0.01);
      });
      expect(w[1]).toBeGreaterThan(w[0]); // the big share stays the widest
    });
  }
  it("even a very narrow bar (300px) is shared without overflow", () => {
    const w = layoutSegments(300, balanceSegments(counts));
    expect(sum(w) + 2 * SEGMENT_GAP_PX).toBeLessThanOrEqual(300.01);
  });
  it("the CSS minimum is the same rule (min of the cap and a third of the bar)", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={counts} onSelect={() => {}} />);
    expect(h).toContain("min-width:min(112px, calc((100% - 12px) / 3))");
    expect(h).toContain("[overflow-wrap:anywhere]");
    expect(h).toContain("font-size:min(1.125rem, 22cqi)"); // the number shrinks with a narrow segment
    expect(h).toContain("container-type:inline-size");
  });
});

describe("BalanceBar states", () => {
  const counts = { positive: 643, neutral: 14155, negative: 3826 };
  it("hover only on the not selected segments, selected border is strong; aria-controls on the toggle", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={counts} selected="neutral" onSelect={() => {}} controls="r1" />);
    const btns = h.match(/<button[^>]*>/g) ?? [];
    const sel = btns.find((b) => b.includes('aria-pressed="true"'))!;
    expect(sel).toContain("border-foreground/60");
    expect(sel).not.toContain("hover:");
    for (const b of btns.filter((x) => x.includes('aria-pressed="false"'))) {
      expect(b).toContain("hover:bg-muted/40");
      expect(b).not.toContain("border-foreground/60");
    }
    expect(btns.every((b) => b.includes('aria-controls="r1"'))).toBe(true);
  });
  it("with a previous window the delta is shown and spoken", () => {
    const h = renderToStaticMarkup(<BalanceBar counts={counts} prev={{ positive: 600, neutral: 14155, negative: 4000 }} onSelect={() => {}} />);
    expect(h).toContain("Negativo: 3.826 mention, 21%, meno 174 rispetto al periodo precedente. Apri Sentiment");
    expect(h).toContain("Neutro: 14.155 mention, 76%, invariato rispetto al periodo precedente");
    expect(h).toMatch(/text-pos">▼ 174</);
  });
});

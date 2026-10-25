import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Theme } from "@/api";
import { ThemeBubble } from "./ThemeBubble";

const theme = (id: string, name: string): Theme => ({
  id, name, description: "", volume: 10, share: 0.1, sentiment: { pos: 1, neu: 1, neg: 1 }, sentiment_score: 0.1,
  delta_volume_pct: null, trend: [], reach_sum: 100, engagement_avg: 0, top_channel: null,
} as unknown as Theme);

describe("ThemeBubble", () => {
  it("offers a keyboard button per theme when onSelect is given", () => {
    const html = renderToStaticMarkup(<ThemeBubble themes={[theme("a", "Crisi"), theme("b", "Data Center")]} onSelect={() => {}} />);
    expect(html).toContain("Apri il tema Crisi");
    expect(html).toContain("Apri il tema Data Center");
  });
  it("has no buttons without onSelect (read-only use)", () => {
    const html = renderToStaticMarkup(<ThemeBubble themes={[theme("a", "Crisi")]} />);
    expect(html).not.toContain("Apri il tema");
  });
});

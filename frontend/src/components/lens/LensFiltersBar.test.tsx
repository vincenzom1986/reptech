import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { LensFiltersBar } from "./LensFiltersBar";
import { defaultFilters } from "@/lib/lens";
import type { LensPayload } from "@/lib/lens";

const payload = { days: { first: "2026-01-01", last: "2026-03-31" }, channels: ["X"], themes: [], brands: [], total: 10, undated: 0, rows: [] } as unknown as LensPayload;
const html = (over = {}) =>
  renderToStaticMarkup(<LensFiltersBar payload={payload} filters={{ ...defaultFilters(payload.days), ...over }} shown={10} dispatch={() => {}} />);

describe("LensFiltersBar", () => {
  it("has the six period buttons and no Periodo menu", () => {
    const h = html();
    for (const l of ["7 gg", "14 gg", "30 gg", "90 gg", "Tutto", "Personalizzato"]) expect(h).toContain(l);
    expect(h).not.toContain(">Periodo<");
    expect(h).not.toContain("<select><option");
  });
  it("marks Tutto as pressed by default and hides the date fields", () => {
    const h = html();
    expect(h).toMatch(/aria-pressed="true"[^>]*>Tutto</);
    expect(h).not.toContain("Dal");
  });
  it("shows Dal/Al for a custom range", () => {
    const h = html({ period: "custom", from: "2026-02-10", to: "2026-02-20" });
    expect(h).toContain("Dal");
    expect(h).toMatch(/aria-pressed="true"[^>]*>Personalizzato</);
  });
  it("counter says mention con data and has no undated note when undated is 0", () => {
    const h = html();
    expect(h).toContain("10 mention con data su 10");
    expect(h).not.toContain("senza data");
  });
  it("adds the undated note with an explanation when undated > 0", () => {
    const h = renderToStaticMarkup(<LensFiltersBar payload={{ ...payload, undated: 9461 } as LensPayload} filters={defaultFilters(payload.days)} shown={10} dispatch={() => {}} />);
    expect(h).toContain("altre 9.461 senza data (escluse dai grafici)");
    expect(h).toContain('title="');
  });
  it("active quick chip is distinguished by a tinted fill and a ring (not solid magenta: one magenta button per page), inactive ones are the outline", () => {
    const h = html();
    expect(h).toMatch(/bg-secondary[^"]*ring-\[hsl\(var\(--primary-2\)\)\]"[^>]*aria-pressed="true"[^>]*>Tutto</);
    expect(h).not.toMatch(/bg-(primary|secondary)[^"]*"[^>]*aria-pressed="false"/);
  });
  it("explains the undated mentions to screen readers, not only in a tooltip", () => {
    const h = renderToStaticMarkup(<LensFiltersBar payload={{ ...payload, undated: 5 } as LensPayload} filters={defaultFilters(payload.days)} shown={10} dispatch={() => {}} />);
    expect(h).toMatch(/class="sr-only"[^>]*> Queste mention non hanno una data/);
  });
});

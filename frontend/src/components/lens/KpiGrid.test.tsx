import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { KpiGrid } from "./KpiGrid";
import { kpiValueFontSize } from "./kpiFont";

const noop = () => {};
describe("KpiGrid", () => {
  it("all the tiles use the size of the longest value, and no shadow classes are left", () => {
    const h = renderToStaticMarkup(<KpiGrid items={[{ label: "a", value: "478" }, { label: "b", value: "25.476.660" }]} drill={noop} />);
    const size = kpiValueFontSize("25.476.660");
    expect(h.split(`font-size:${size}`).length - 1).toBe(2);
    expect(h).not.toContain("shadow");
  });
  it("a counted tile keeps the final value for screen readers and hides the animated one", () => {
    const h = renderToStaticMarkup(<KpiGrid items={[{ label: "Mention", value: "1.432", count: 1432 }]} drill={noop} />);
    expect(h).toContain('<span class="sr-only">1.432</span>');
    expect(h).toContain('aria-hidden="true"');
  });
});

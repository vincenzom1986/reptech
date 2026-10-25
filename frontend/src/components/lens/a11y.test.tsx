import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { LineChart } from "./LineChart";
import { Donut } from "./Donut";
import { DataTable } from "./DataTable";
import { KpiGrid } from "./KpiGrid";
import { LensCard } from "./LensCard";
import { StackBars } from "./StackBars";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";

const noop = () => {};
const count = (h: string, re: RegExp) => (h.match(re) ?? []).length;
const svgOf = (h: string) => (h.match(/<svg[\s\S]*?<\/svg>/g) ?? []).join("");

describe("accessibility structure", () => {
  it("LensCard title is an h2", () => {
    const h = renderToStaticMarkup(<LensCard title="Titolo"><p>x</p></LensCard>);
    expect(h).toContain("<h2");
    expect(h).not.toContain("<h3");
  });
  it("LineChart: no role=button inside the svg; sr-only table and Picchi buttons remain", () => {
    const days = { first: "2026-10-01", last: "2026-10-03" };
    const rows = [row({ d: "2026-10-02", s: "negative" }), row({ d: "2026-10-01", s: "negative" })];
    const h = renderToStaticMarkup(<LineChart rows={rows} filters={defaultFilters(days)} days={days} series={["negative"]} title="T" drill={noop} />);
    expect(svgOf(h)).not.toContain('role="button"');
    expect(svgOf(h)).not.toContain("tabindex");
    expect(h).toContain('<table class="sr-only');
    expect(count(h, /<button type="button"/g)).toBeGreaterThan(0);
  });
  it("Donut: no role=button inside the svg; one legend button per sentiment", () => {
    const rows = [row({ s: "positive" }), row({ s: "negative" }), row({ s: "neutral" })];
    const h = renderToStaticMarkup(<Donut rows={rows} drill={noop} />);
    expect(svgOf(h)).not.toContain('role="button"');
    expect(count(h, /role="button"/g)).toBe(3);
  });
  it("DataTable: row with cell drills is not a button; row-only drill stays a button; no nesting", () => {
    const rs = [row({}), row({})];
    const h = renderToStaticMarkup(<DataTable head={["A", "B"]} title="t" drill={noop}
      rows={[[{ v: "a", rows: rs }, 1], ["b", 2]]} rowDrill={[["r0", rs], ["r1", rs]]} />);
    const trs = h.match(/<tr[^>]*>/g)!;
    expect(trs[1]).not.toContain('role="button"'); // row 0: has a clickable cell
    expect(trs[2]).toContain('role="button"'); // row 1: only rowDrill
    expect(count(h, /role="button"/g)).toBe(2);
  });
  it("KpiGrid: one role=button per clickable tile", () => {
    const rs = [row({})];
    const h = renderToStaticMarkup(<KpiGrid items={[{ label: "a", value: "1", rows: rs }, { label: "b", value: "2" }]} drill={noop} />);
    expect(count(h, /role="button"/g)).toBe(1);
  });
  it("StackBars: no button nested in a button", () => {
    const h = renderToStaticMarkup(<StackBars rows={[row({ s: "positive" }), row({ s: "negative" })]} by="p" title="C" drill={noop} />);
    expect(count(h, /role="button"/g)).toBe(3); // label + 2 segments, none inside another
    // the row container itself carries no role
    expect(h).not.toMatch(/<div[^>]*role="button"[^>]*class="[^"]*my-1\.5/);
  });
});

describe("LineChart keyboard drill per day", () => {
  it("days with rows have a named button in the table; empty days do not; svg has none", () => {
    const days = { first: "2026-10-01", last: "2026-10-03" };
    const rows = [row({ d: "2026-10-02", s: "negative" })];
    const h = renderToStaticMarkup(<LineChart rows={rows} filters={defaultFilters(days)} days={days} series={["negative"]} title="T" drill={noop} />);
    const table = h.slice(h.indexOf("<table"));
    expect(table).toContain('aria-label="02/10/2026: 1 mention, apri"');
    expect(table).not.toContain("01/10/2026: ");
    expect(count(table, /<button/g)).toBe(1);
    expect(svgOf(h)).not.toContain("<button");
    expect(svgOf(h)).not.toContain('role="button"');
  });
});

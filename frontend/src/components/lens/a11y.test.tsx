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
  it("DataTable: rows and cells keep their table roles; the controls are real buttons inside the cells", () => {
    const rs = [row({}), row({})];
    const h = renderToStaticMarkup(<DataTable head={["A", "B"]} title="t" drill={noop}
      rows={[[{ v: "a", rows: rs }, 1], ["b", 2]]} rowDrill={[["r0", rs], ["r1", rs]]} />);
    // no row or cell turned into a button (that hid them from table navigation and nested the "apri" links)
    expect(h).not.toContain('role="button"');
    expect(h).not.toContain("tabindex");
    const trs = h.match(/<tr[^>]*>[\s\S]*?<\/tr>/g)!;
    // row 0 has a clickable cell: one button there, the row itself opens nothing
    expect(count(trs[1], /<button/g)).toBe(1);
    expect(trs[1]).toContain('aria-label="t: 2 mention"');
    // row 1 only has the row drill: a button in its first cell, named after the row
    expect(count(trs[2], /<button/g)).toBe(1);
    expect(trs[2]).toMatch(/<td[^>]*><button[^>]*aria-label="r1: 2 mention, apri"/);
  });
  it("DataTable: a link in a drilled row is not inside the row's button", () => {
    const rs = [row({})];
    const h = renderToStaticMarkup(<DataTable head={["Data", "Link"]} title="t" drill={noop}
      rows={[["01/01/2026", <a key="l" href="https://x.test/p">apri</a>]]} rowDrill={[["r0", rs]]} />);
    expect(h).not.toMatch(/<button[^>]*>(?:(?!<\/button>)[\s\S])*<a /);
    expect(count(h, /<button/g)).toBe(1);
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

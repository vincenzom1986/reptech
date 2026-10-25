import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { LineChart } from "./LineChart";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";

const noop = () => {};

describe("LineChart", () => {
  it("uses round ticks and declares the section scale", () => {
    const days = { first: "2026-10-01", last: "2026-10-03" };
    const rows = [...Array.from({ length: 102 }, () => row({ d: "2026-10-02", s: "negative" })), row({ d: "2026-10-01", s: "negative" })];
    const html = renderToStaticMarkup(
      <LineChart rows={rows} filters={defaultFilters(days)} days={days} series={["negative"]} title="Negative per giorno" drill={noop} />,
    );
    for (const t of [">50<", ">100<", ">150<"]) expect(html).toContain(t);
    expect(html).toContain("scala di questa sezione");
  });
  it("renders without NaN when there are no rows", () => {
    const days = { first: "2026-10-01", last: "2026-10-03" };
    const html = renderToStaticMarkup(
      <LineChart rows={[]} filters={defaultFilters(days)} days={days} series={["negative"]} title="x" drill={noop} />,
    );
    expect(html).not.toContain("NaN");
  });
});

describe("LineChart dates", () => {
  it("shows Italian dates in axis, peaks and titles", () => {
    const days = { first: "2026-10-01", last: "2026-10-14" };
    const rows = [...Array.from({ length: 3 }, () => row({ d: "2026-10-14", s: "negative" })), row({ d: "2026-10-01", s: "negative" })];
    const html = renderToStaticMarkup(
      <LineChart rows={rows} filters={defaultFilters(days)} days={days} series={["negative"]} title="Negative per giorno" drill={noop} />,
    );
    expect(html).toContain(">01/10<");
    expect(html).toContain("mer 14 ott (3)");
    expect(html).not.toMatch(/2026-10-\d\d/);
  });
});

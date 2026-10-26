import { describe, expect, it } from "vitest";
import { defaultFilters } from "./filters";
import { audienceFiltersFromLens, ignoredFiltersNote } from "./audienceFilters";

const days = { first: "2026-09-01", last: "2026-09-30" };

describe("audienceFiltersFromLens", () => {
  it("whole period and no filters: empty query (hits the server's warmed cache)", () => {
    expect(audienceFiltersFromLens(defaultFilters(days), days)).toEqual({ filters: {}, ignored: [] });
  });
  it("a narrower period, channel and brand go to the server", () => {
    const f = { ...defaultFilters(days), from: "2026-09-10", to: "2026-09-20", channel: "Instagram", brand: "Acme" };
    expect(audienceFiltersFromLens(f, days)).toEqual({
      filters: { from: "2026-09-10", to: "2026-09-20", channel: "Instagram", brand: "Acme" }, ignored: [],
    });
  });
  it("only one end of the period moved: both ends are sent", () => {
    const f = { ...defaultFilters(days), from: "2026-09-10" };
    expect(audienceFiltersFromLens(f, days).filters).toEqual({ from: "2026-09-10", to: "2026-09-30" });
  });
  it("no data range: from/to as they are", () => {
    const f = { ...defaultFilters(null), from: "2026-01-01", to: "" };
    expect(audienceFiltersFromLens(f, null).filters).toEqual({ from: "2026-01-01" });
  });
  it("filters computed only in the browser are listed as ignored", () => {
    const f = { ...defaultFilters(days), theme: "Prezzi", content: "comments" as const, owner: "acme", excludeOwn: true };
    const t = audienceFiltersFromLens(f, days);
    expect(t.filters).toEqual({});
    expect(t.ignored).toEqual(["Tema", "Contenuto", "Account del post", "Escludi i nostri account"]);
  });
  it("the unknown channel cannot be filtered on the server", () => {
    const t = audienceFiltersFromLens({ ...defaultFilters(days), channel: "(sconosciuto)" }, days);
    expect(t.filters).toEqual({});
    expect(t.ignored).toEqual(["Canale «(sconosciuto)»"]);
  });
});

describe("ignoredFiltersNote", () => {
  it("null, singular, plural", () => {
    expect(ignoredFiltersNote([])).toBeNull();
    expect(ignoredFiltersNote(["Tema"])).toMatch(/^Il filtro Tema non si applica/);
    expect(ignoredFiltersNote(["Tema", "Contenuto", "Account del post"])).toMatch(/^I filtri Tema, Contenuto e Account del post non si applicano/);
  });
});

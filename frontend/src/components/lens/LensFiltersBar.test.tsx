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
  it("shows no counter and no undated note when everything is shown", () => {
    const h = html();
    expect(h).not.toContain("mention");
    expect(h).not.toContain("senza data");
    expect(h).toMatch(/aria-live="polite"[^>]*><\/span>/);
  });
  it("shows «N su T mention» only when the filters narrow the data down", () => {
    const h = renderToStaticMarkup(<LensFiltersBar payload={payload} filters={defaultFilters(payload.days)} shown={4} dispatch={() => {}} />);
    expect(h).toContain("4 su 10 mention");
  });
  it("adds the undated note with an explanation when undated > 0, even with no counter", () => {
    const h = renderToStaticMarkup(<LensFiltersBar payload={{ ...payload, undated: 9461 } as LensPayload} filters={defaultFilters(payload.days)} shown={10} dispatch={() => {}} />);
    expect(h).toContain("9.461 mention senza data, escluse dai grafici");
    expect(h).toContain('title="');
    expect(h).not.toContain(" su 10 mention");
  });
  it("the reset button reads «Azzera filtri»", () => {
    const h = html();
    expect(h).toContain("Azzera filtri");
    expect(h).not.toContain(">Reset<");
  });
  it("renders the notice tag in the same row", () => {
    const h = renderToStaticMarkup(<LensFiltersBar payload={payload} filters={defaultFilters(payload.days)} shown={10} dispatch={() => {}} notice={<span>68% senza tema</span>} />);
    expect(h).toContain("68% senza tema");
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

describe("LensFiltersBar · post e commenti", () => {
  const p2 = { ...payload, owners: [{ k: "veralab", n: "VeraLab", c: 3925 }], own_accounts: ["veralab", "overskin"] } as unknown as LensPayload;
  const h2 = (over = {}) => renderToStaticMarkup(<LensFiltersBar payload={p2} filters={{ ...defaultFilters(p2.days), ...over }} shown={10} dispatch={() => {}} />);
  it("shows Contenuto, Account del post with the count and the own-accounts switch", () => {
    const h = h2();
    expect(h).toContain(">Contenuto<");
    expect(h).toContain("Solo commenti");
    expect(h).toContain(">Account del post<");
    expect(h).toContain("@VeraLab (3.925)");
    expect(h).toMatch(/aria-pressed="false"[^>]*>Escludi i miei account</);
    expect(h2({ excludeOwn: true })).toMatch(/aria-pressed="true"[^>]*>Escludi i miei account</);
  });
  it("hides Account del post without owners and the switch without own accounts", () => {
    const h = html();
    expect(h).toContain(">Contenuto<");
    expect(h).not.toContain("Account del post");
    expect(h).not.toContain("Escludi i miei account");
  });
});

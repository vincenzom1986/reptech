import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Insight } from "@/api";
import { SavedInsight } from "./InsightPanel";

const content = { summary: "Sentiment prevalentemente negativo su 18.050 mention.", themes: [], anomalies: [], recommendations: [], caveats: [] };
const old: Insight = { content, filters: null, created_at: "2026-10-24T09:30:00", mentions_saved: null, mentions_now: 11507 };

describe("SavedInsight", () => {
  it("an old summary: strong warning first, text dimmed but still there, no repeated soft notice", () => {
    const html = renderToStaticMarkup(<SavedInsight insight={old} filters={{}} dataRange={{ first: "2026-10-01", last: "2026-10-29" }} />);
    expect(html).toContain("Questa analisi è vecchia: è stata generata il 24/10/2026");
    expect(html).toContain("(fino al 29/10/2026)");
    expect(html).toContain('data-outdated="true"');
    expect(html).toContain("opacity-70");
    expect(html).toContain("Sentiment prevalentemente negativo su 18.050 mention.");
    expect(html).not.toContain("non posso dirti se è aggiornata");
    expect(html.indexOf("Questa analisi è vecchia")).toBeLessThan(html.indexOf("Sentiment prevalentemente"));
  });
  it("old summary made recognisable by a later import too", () => {
    const html = renderToStaticMarkup(<SavedInsight insight={old} filters={{}} dataRange={{ first: "2026-10-01", last: "2026-10-23" }} lastImport="2026-10-26T03:00:00" />);
    expect(html).toContain("Questa analisi è vecchia");
  });
  it("without any sign of newer data: the honest soft notice, text not dimmed", () => {
    const html = renderToStaticMarkup(<SavedInsight insight={old} filters={{}} dataRange={{ first: "2026-10-01", last: "2026-10-23" }} />);
    expect(html).not.toContain("Questa analisi è vecchia");
    expect(html).toContain("non posso dirti se è aggiornata");
    expect(html).not.toContain("data-outdated");
  });
  it("an up-to-date summary has no warning", () => {
    const fresh: Insight = { ...old, created_at: "2026-10-29T18:00:00", mentions_saved: 11507 };
    const html = renderToStaticMarkup(<SavedInsight insight={fresh} filters={{}} dataRange={{ first: "2026-10-01", last: "2026-10-29" }} />);
    expect(html).not.toContain("⚠");
  });
});

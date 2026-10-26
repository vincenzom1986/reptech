import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { AiUsageSummary } from "@/api";
import { AiCapView, AiUsageView } from "./AiUsagePanel";

const summary: AiUsageSummary = {
  month: "2026-10", total_eur: 1.2345, tokens_in: 12000, tokens_out: 3400, calls: 5, unpriced_calls: 2,
  by_feature: [{ feature: "themes", calls: 2, tokens_in: 9000, tokens_out: 2000, cost_eur: 1 }, { feature: "age_refine", calls: 3, tokens_in: 3000, tokens_out: 1400, cost_eur: null }],
  by_model: [{ model: "openrouter/deepseek/deepseek-chat", calls: 5, tokens_in: 12000, tokens_out: 3400, cost_eur: 1.2345 }],
  recent: [{ created_at: "2026-10-25T10:00:00", feature: "sentiment", model: "openai/gpt-4o-mini", project_id: 3, tokens_in: 100, tokens_out: 20, cost_eur: null, status: "ok" }],
  cap_eur: 5, cap_mode: "warn",
};
const noop = () => {};
const recent = (n: number) => Array.from({ length: n }, (_, i) => ({ ...summary.recent[0], created_at: `2026-10-25T10:${String(i).padStart(2, "0")}:00` }));
const rows = (html: string) => (html.match(/<tr>/g) ?? []).length;

describe("AiUsageView", () => {
  it("shows the month total, the tables with Italian feature labels and the unpriced line", () => {
    const html = renderToStaticMarkup(<AiUsageView summary={summary} timeZone="UTC" />);
    expect(html).toContain("Consumi");
    expect(html).toContain("1,23 €");
    expect(html).toContain("Temi");
    expect(html).toContain("Età (AI)");
    expect(html).toContain("Sentiment");
    expect(html).toContain("2 chiamate senza prezzo");
    expect(html).toContain("openrouter/deepseek/deepseek-chat");
    // no price -> tokens and «n/d», never 0 €
    expect(html).toContain("costo non stimabile");
  });
  it("dates as gg/mm/aaaa hh:mm in local time (server sends naive UTC)", () => {
    expect(renderToStaticMarkup(<AiUsageView summary={summary} timeZone="Europe/Rome" />)).toContain("25/10/2026 11:00");
    expect(renderToStaticMarkup(<AiUsageView summary={summary} timeZone="UTC" />)).not.toContain("2026-10-25");
  });
  it("unpriced calls: an invitation with a button to the price table", () => {
    const html = renderToStaticMarkup(<AiUsageView summary={summary} onGoToPrices={noop} />);
    expect(html).toContain("Inserisci il prezzo dei modelli");
    expect(html).toMatch(/<button[^>]*>Vai ai prezzi dei modelli<\/button>/);
    const priced = { ...summary, unpriced_calls: 0, by_feature: [summary.by_feature[0]], recent: [{ ...summary.recent[0], cost_eur: 0.01 }] };
    expect(renderToStaticMarkup(<AiUsageView summary={priced} onGoToPrices={noop} />)).not.toContain("Vai ai prezzi");
  });
  it("last calls: 5 shown, then «Mostra tutte (N)» / «Mostra meno»", () => {
    const many = { ...summary, recent: recent(20) };
    const few = renderToStaticMarkup(<AiUsageView summary={many} onToggleAll={noop} />);
    // 2 group-table header rows + 2 group rows + 1 model row + 1 recent header + 5 recent rows
    expect(rows(few)).toBe(2 + 2 + 1 + 1 + 5);
    expect(few).toContain("Mostra tutte (20)");
    expect(few).toContain('aria-expanded="false"');
    const all = renderToStaticMarkup(<AiUsageView summary={many} showAll onToggleAll={noop} />);
    expect(rows(all)).toBe(2 + 2 + 1 + 1 + 20);
    expect(all).toContain("Mostra meno");
    expect(renderToStaticMarkup(<AiUsageView summary={{ ...summary, recent: recent(5) }} onToggleAll={noop} />)).not.toContain("Mostra tutte");
  });
  it("no calls: an honest empty state", () => {
    const html = renderToStaticMarkup(<AiUsageView summary={{ ...summary, calls: 0, unpriced_calls: 0, by_feature: [], by_model: [], recent: [], total_eur: 0 }} />);
    expect(html).toContain("Nessuna chiamata AI questo mese");
  });
});

describe("AiCapView", () => {
  it("admin (not owner) reads the cap, owner gets the field and Avvisa / Blocca", () => {
    const ro = renderToStaticMarkup(<AiCapView summary={summary} canEdit={false} capDraft="" onCapDraft={noop} modeDraft="warn" onModeDraft={noop} onSaveCap={noop} saving={false} />);
    expect(ro).toContain("Tetto mensile: 5,00 €");
    expect(ro).not.toContain("<input");
    const rw = renderToStaticMarkup(<AiCapView summary={summary} canEdit capDraft="5" onCapDraft={noop} modeDraft="block" onModeDraft={noop} onSaveCap={noop} saving={false} />);
    expect(rw).toContain("Tetto mensile");
    expect(rw).toContain("Avvisa");
    expect(rw).toContain("Blocca");
    expect(rw).toContain("vuoto = nessun tetto");
  });
});

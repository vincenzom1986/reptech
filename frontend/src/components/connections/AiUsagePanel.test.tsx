import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { AiUsageSummary } from "@/api";
import { AiUsageView } from "./AiUsagePanel";

const summary: AiUsageSummary = {
  month: "2026-10", total_eur: 1.2345, tokens_in: 12000, tokens_out: 3400, calls: 5, unpriced_calls: 2,
  by_feature: [{ feature: "themes", calls: 2, tokens_in: 9000, tokens_out: 2000, cost_eur: 1 }, { feature: "age_refine", calls: 3, tokens_in: 3000, tokens_out: 1400, cost_eur: null }],
  by_model: [{ model: "openrouter/deepseek/deepseek-chat", calls: 5, tokens_in: 12000, tokens_out: 3400, cost_eur: 1.2345 }],
  recent: [{ created_at: "2026-10-25T10:00:00", feature: "sentiment", model: "openai/gpt-4o-mini", project_id: 3, tokens_in: 100, tokens_out: 20, cost_eur: null, status: "ok" }],
  cap_eur: 5, cap_mode: "warn",
};
const noop = () => {};

describe("AiUsageView", () => {
  it("shows the month total, the tables with Italian feature labels and the unpriced line", () => {
    const html = renderToStaticMarkup(<AiUsageView summary={summary} canEdit={false} capDraft="" onCapDraft={noop} modeDraft="warn" onModeDraft={noop} onSaveCap={noop} saving={false} />);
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
  it("admin (not owner) reads the cap, owner gets the field and Avvisa / Blocca", () => {
    const ro = renderToStaticMarkup(<AiUsageView summary={summary} canEdit={false} capDraft="" onCapDraft={noop} modeDraft="warn" onModeDraft={noop} onSaveCap={noop} saving={false} />);
    expect(ro).toContain("Tetto mensile: 5,00 €");
    expect(ro).not.toContain("<input");
    const rw = renderToStaticMarkup(<AiUsageView summary={summary} canEdit capDraft="5" onCapDraft={noop} modeDraft="block" onModeDraft={noop} onSaveCap={noop} saving={false} />);
    expect(rw).toContain("Tetto mensile");
    expect(rw).toContain("Avvisa");
    expect(rw).toContain("Blocca");
    expect(rw).toContain("vuoto = nessun tetto");
  });
  it("no calls: an honest empty state", () => {
    const html = renderToStaticMarkup(<AiUsageView summary={{ ...summary, calls: 0, unpriced_calls: 0, by_feature: [], by_model: [], recent: [], total_eur: 0 }} canEdit={false} capDraft="" onCapDraft={noop} modeDraft="warn" onModeDraft={noop} onSaveCap={noop} saving={false} />);
    expect(html).toContain("Nessuna chiamata AI questo mese");
  });
});

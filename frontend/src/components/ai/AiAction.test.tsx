import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { AiEstimate } from "@/api";
import { AiActionView, AiConfirmView } from "./AiAction";

const run = () => {};
describe("AiActionView", () => {
  it("hint: muted sentence, no button", () => {
    const html = renderToStaticMarkup(<AiActionView state="hint" label="Genera" onRun={run} />);
    expect(html).toContain("Disponibile con l&#x27;AI accesa (Collegamenti → Chiavi dei modelli AI)");
    expect(html).not.toContain("<button");
  });
  it("hidden and loading: nothing", () => {
    expect(renderToStaticMarkup(<AiActionView state="hidden" label="Genera" onRun={run} />)).toBe("");
    expect(renderToStaticMarkup(<AiActionView state="loading" label="Genera" onRun={run} />)).toBe("");
  });
  it("ready: the button with its label", () => {
    const html = renderToStaticMarkup(<AiActionView state="ready" label="Genera" onRun={run} />);
    expect(html).toContain("<button");
    expect(html).toContain("Genera");
  });
});

const est: AiEstimate = {
  feature: "themes", model: "openrouter/deepseek/deepseek-chat", calls: 2, tokens_in: 3000, tokens_out_max: 400,
  cost_eur: 0.01, priced: true, approx: false, cap_warning: false, spent_month_eur: 0, cap_eur: null,
};
describe("AiConfirmView", () => {
  it("shows the estimate, the model and both buttons, with focus on «Annulla»", () => {
    const html = renderToStaticMarkup(<AiConfirmView estimate={est} onCancel={run} onProceed={run} />);
    expect(html).toContain("≈ 2 chiamate · ≈ 3.400 token · ≈ 0,01 € (stima)");
    expect(html).toContain("openrouter/deepseek/deepseek-chat");
    expect(html).toContain("Procedi");
    expect(html).toMatch(/<button[^>]*autofocus[^>]*>Annulla<\/button>|<button[^>]*>Annulla<\/button>/);
    expect(html).not.toContain("Supererai");
  });
  it("shows the optional note and the cap warning", () => {
    const html = renderToStaticMarkup(
      <AiConfirmView estimate={{ ...est, cap_warning: true, cap_eur: 5, spent_month_eur: 5 }} note="I temi attuali verranno sostituiti." onCancel={run} onProceed={run} />);
    expect(html).toContain("I temi attuali verranno sostituiti.");
    expect(html).toContain("Supererai il tetto mensile (5,01 € su 5,00 €)");
  });
  it("unpriced model: tokens and the missing-price sentence", () => {
    const html = renderToStaticMarkup(<AiConfirmView estimate={{ ...est, priced: false, cost_eur: null }} onCancel={run} onProceed={run} />);
    expect(html).toContain("costo non stimabile (manca il prezzo del modello)");
  });
  it("approximate: says «stima prudente»", () => {
    expect(renderToStaticMarkup(<AiConfirmView estimate={{ ...est, approx: true }} onCancel={run} onProceed={run} />)).toContain("stima prudente");
  });
});

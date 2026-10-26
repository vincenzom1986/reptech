import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { AiPrice } from "@/api";
import { AiPricesView } from "./AiPricesEditor";

const prices: AiPrice[] = [
  { model: "openai/gpt-4o-mini", input_eur_per_mtok: 0.15, output_eur_per_mtok: 0.6, updated_at: "2026-10-25T10:00:00", list_input_usd_per_mtok: 0.15, list_output_usd_per_mtok: 0.6 },
  { model: "openrouter/deepseek/deepseek-chat", input_eur_per_mtok: null, output_eur_per_mtok: null, updated_at: null, list_input_usd_per_mtok: 0.27, list_output_usd_per_mtok: 1.1 },
  { model: "mistral/used-recent", input_eur_per_mtok: null, output_eur_per_mtok: null, updated_at: null, list_input_usd_per_mtok: null, list_output_usd_per_mtok: null },
];
const noop = () => {};
const view = (over: Partial<Parameters<typeof AiPricesView>[0]> = {}) =>
  renderToStaticMarkup(<AiPricesView prices={prices} canEdit drafts={{}} onDraft={noop} onSave={noop} onRemove={noop} busy={null} newModel="" onNewModel={noop} onRate={noop} onPrefill={noop} onSaveAll={noop} {...over} />);

describe("AiPricesView", () => {
  it("owner: a row per model with two €/Mtok fields", () => {
    const html = view();
    expect(html).toContain("openai/gpt-4o-mini");
    expect(html).toContain("€ per milione di token");
    expect(html).toContain('value="0,15"');
    expect(html).toContain("Prezzo mancante");
    expect((html.match(/<input/g) ?? []).length).toBeGreaterThanOrEqual(6);
    expect(html).toContain("Aggiungi un modello");
  });
  it("read-only list price column in USD, «—» when the catalog does not know the model, and says it is indicative", () => {
    const html = view();
    expect(html).toContain("Listino (USD/Mtok)");
    expect(html).toContain("0,27 / 1,1");
    expect(html).toContain("—");
    expect(html).toContain("solo indicativo: verifica sul sito del servizio");
  });
  it("prefill: disabled until the exchange rate is valid, nothing saved by itself", () => {
    const off = view({ rate: "" });
    expect(off).toContain("Cambio: 1 USD = … €");
    expect(off).toMatch(/<button[^>]*disabled=""[^>]*>Precompila in € dal listino<\/button>/);
    const on = view({ rate: "0,92" });
    expect(on).not.toMatch(/<button[^>]*disabled=""[^>]*>Precompila/);
    expect(on).toContain("niente viene salvato");
    expect(on).not.toContain("Salva i prezzi precompilati");
  });
  it("«Salva i prezzi precompilati (N)» appears when drafts are filled in", () => {
    const html = view({ drafts: { "openrouter/deepseek/deepseek-chat": { input: "0,2484", output: "1,012" } } });
    expect(html).toContain("Salva i prezzi precompilati (1)");
  });
  it("admin: read only, no inputs and no prefill", () => {
    const html = view({ canEdit: false });
    expect(html).not.toContain("<input");
    expect(html).not.toContain("Precompila");
    expect(html).toContain("0,15");
    expect(html).toContain("0,27 / 1,1");
  });
});

it("says the list price is loading while the server catalog is not ready", () => {
  const html = renderToStaticMarkup(<AiPricesView prices={prices.map((p) => ({ ...p, list_pending: true }))} canEdit drafts={{}} onDraft={() => {}} onSave={() => {}} onRemove={() => {}} busy={null} newModel="" onNewModel={() => {}} onRate={() => {}} onPrefill={() => {}} onSaveAll={() => {}} />);
  expect(html).toContain("Sto caricando il listino");
  const ready = renderToStaticMarkup(<AiPricesView prices={prices} canEdit drafts={{}} onDraft={() => {}} onSave={() => {}} onRemove={() => {}} busy={null} newModel="" onNewModel={() => {}} onRate={() => {}} onPrefill={() => {}} onSaveAll={() => {}} />);
  expect(ready).not.toContain("Sto caricando il listino");
});

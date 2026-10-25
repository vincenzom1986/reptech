import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AiPricesView } from "./AiPricesEditor";

const prices = [
  { model: "openai/gpt-4o-mini", input_eur_per_mtok: 0.15, output_eur_per_mtok: 0.6, updated_at: "2026-10-25T10:00:00" },
  { model: "openrouter/deepseek/deepseek-chat", input_eur_per_mtok: null, output_eur_per_mtok: null, updated_at: null },
];
const noop = () => {};

describe("AiPricesView", () => {
  it("owner: a row per model with two €/Mtok fields and a note that no price is built in", () => {
    const html = renderToStaticMarkup(<AiPricesView prices={prices} canEdit drafts={{}} onDraft={noop} onSave={noop} onRemove={noop} busy={null} newModel="" onNewModel={noop} />);
    expect(html).toContain("openai/gpt-4o-mini");
    expect(html).toContain("€ per milione di token");
    expect(html).toContain('value="0,15"');
    expect(html).toContain("Prezzo mancante");
    expect((html.match(/<input/g) ?? []).length).toBeGreaterThanOrEqual(4);
    expect(html).toContain("Aggiungi un modello");
  });
  it("admin: read only, no inputs", () => {
    const html = renderToStaticMarkup(<AiPricesView prices={prices} canEdit={false} drafts={{}} onDraft={noop} onSave={noop} onRemove={noop} busy={null} newModel="" onNewModel={noop} />);
    expect(html).not.toContain("<input");
    expect(html).toContain("0,15");
  });
});

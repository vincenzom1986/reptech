import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiField, RdiSettingsResponse } from "@/api";
import { DataStepView, DataSummary } from "./DataStep";
import { emptyDraft } from "./draft";
import { preview, run } from "./testFixtures";

const noop = () => {};
const F = (key: string, over: Partial<RdiField> = {}): RdiField =>
  ({ key, group: "Motori", type: "text", label: `L ${key}`, description: "D", default: "", ...over });
const SETTINGS: RdiSettingsResponse = {
  schema: [F("sentiment_engine", { type: "select", options: [{ value: "auto", label: "Automatico" }] }),
    F("topic_engine", { type: "select", options: [{ value: "auto", label: "Automatico" }] }), F("llm_model", { type: "model" }),
    F("llm_topic_names", { type: "bool" }), F("embedding_model")],
  values: { sentiment_engine: "auto" }, defaults: {}, models: [],
};
const file = (n: string) => new File(["x"], n);
const full = { ...emptyDraft(), train: file("training.xlsx"), test: file("test.csv"), taxonomy: file("tassonomia.json"),
  opts: { sentiment_engine: "auto" }, trainCols: { id: "ID", text: "Post", sentiment: "Sent", topic: "Topic" }, testCols: { id: "id", text: "testo" } };
const view = (over: Partial<Parameters<typeof DataStepView>[0]> = {}) => renderToStaticMarkup(
  <DataStepView draft={full} onChange={noop} preview={preview()} previewBusy={false} settings={SETTINGS} busy={false}
    onReread={noop} onRetryPreview={noop} onKit={noop} onRehearsal={noop} {...over} />);

describe("passo Dati", () => {
  it("tre file con quanto è stato capito, anteprima di 6 righe, colonne riconosciute", () => {
    const html = view();
    expect(html).toContain("Training set");
    expect(html).toContain("training.xlsx · 3000 righe");
    expect(html).toContain("3 topic (2 macro-topic, 1 specificazioni), 1 con propagazione");
    expect(html).toContain("post di prova 5");
    expect((html.match(/<tr/g) ?? []).length).toBeGreaterThanOrEqual(7);
    expect(html).toMatch(/<option value="Post" selected="">Post<\/option>/);
  });
  it("colonna destra: configurazione, dati reali, distribuzione, kit di prova", () => {
    const html = view();
    expect(html).toContain("Configurazione del giro");
    expect(html).toContain('id="rdi-sentiment_engine"');
    expect(html).toContain('id="rdi-dati-reali"');
    expect(html).toContain("negativo 1500 (50%)");
    expect(html).toContain("Carte (800)");
    expect(html).toContain("Usa un kit di prova");
    expect(html).toContain("Kit B (Excel)");
  });
  it("errori dell'anteprima e rilettura con le colonne scelte", () => {
    const html = view({ preview: preview({ ok: false, errors: ["Training: colonna del testo non trovata"] }),
      draft: { ...full, colsTouched: true } });
    expect(html).toContain("Training: colonna del testo non trovata");
    expect(html).toContain("Rileggi con queste colonne");
  });
  it("avvio rifiutato: il motivo del blocco «Dati reali» in un alert, gli altri errori con «Errore:»", () => {
    const blocked = view({ startError: "Giro con dati reali bloccato: deployment Global" });
    expect(blocked).toMatch(/role="alert"[^>]*>Giro con dati reali bloccato: deployment Global</);
    expect(view({ startError: "rete" })).toMatch(/role="alert"[^>]*>Errore: rete</);
    expect(view()).not.toContain("Errore:");
  });
  it("anteprima fallita: errore e «Rileggi»; senza anteprima né errore «Anteprima non disponibile»", () => {
    const failed = view({ preview: null, previewError: "Errore di rete" });
    expect(failed).toMatch(/role="alert"[^>]*>Errore di rete</);
    expect(failed).toMatch(/>Rileggi<\/button>/);
    expect(view({ preview: null })).toContain("Anteprima non disponibile");
    expect(view({ preview: null, previewBusy: true })).not.toContain("Anteprima non disponibile");
  });
  it("senza file: invito a caricarli", () => {
    const html = view({ draft: emptyDraft(), preview: null });
    expect(html).toContain("Carica training, test e tassonomia");
  });
  it("giro già avviato: riepilogo in sola lettura", () => {
    const html = renderToStaticMarkup(<DataSummary run={run({ config: { sentiment_engine: "auto", topic_engine: "local", llm_model: "azure/gpt" } })} />);
    expect(html).toContain("training.xlsx");
    expect(html).toContain("azure/gpt");
    expect(html).toContain("Dati reali");
  });
});

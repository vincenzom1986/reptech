import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiField, RdiSettingsResponse } from "@/api";
import { DataStepView, DataSummary } from "./DataStep";
import { changeOption, emptyDraft, switchSource } from "./draft";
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
const full = { ...emptyDraft(), source: "bank" as const, train: file("training.xlsx"), test: file("test.csv"), taxonomy: file("tassonomia.json"),
  opts: { sentiment_engine: "auto" }, trainCols: { id: "ID", text: "Post", sentiment: "Sent", topic: "Topic" }, testCols: { id: "id", text: "testo" } };
const view = (over: Partial<Parameters<typeof DataStepView>[0]> = {}) => renderToStaticMarkup(
  <DataStepView draft={full} onChange={noop} onSource={noop} preview={preview()} previewBusy={false} settings={SETTINGS} busy={false}
    onReread={noop} onRetryPreview={noop} onSynthetic={noop} onRehearsal={noop} {...over} />);

describe("passo Dati", () => {
  it("tre file con quanto è stato capito, anteprima di 6 righe, colonne riconosciute", () => {
    const html = view();
    expect(html).toContain("Training (etichettato)");
    expect(html).toContain("Test (da classificare)");
    expect(html).toContain("training.xlsx · 3000 righe");
    expect(html.split("training.xlsx").length - 1).toBe(1);
    expect(html).toContain("3 topic (2 macro-topic, 1 specificazioni), 1 con propagazione");
    expect(html).toContain("post di prova 5");
    expect(html).toMatch(/<option value="Post" selected="">Post<\/option>/);
    expect((html.match(/Sostituisci file/g) ?? []).length).toBe(3);
    expect((html.match(/Scegli file</g) ?? []).length).toBe(1);
    expect((html.match(/✓/g) ?? []).length).toBe(3);
    expect(html).not.toContain("Nessun file selezionato");
  });
  it("anteprima: al massimo 6 righe, intestazioni di colonna e didascalia", () => {
    const p = preview();
    const html = view({ preview: { ...p, train: { ...p.train!, esempi: Array.from({ length: 8 }, (_, i) =>
      ({ id: i < 2 ? "dup" : `t${i}`, testo: `riga ${i}`, sentiment: "neutro", topic: ["Carte"] })) } } });
    const train = html.slice(html.indexOf("<table"), html.indexOf("</table>"));
    expect((train.match(/<tbody[\s\S]*/)![0].match(/<tr/g) ?? []).length).toBe(6);
    expect(train).not.toContain("riga 6");
    expect(train).toContain('<caption class="sr-only">');
    expect((train.match(/<th scope="col"/g) ?? []).length).toBe(4);
  });
  it("configurazione: una sola etichetta per i campi sì/no, descrizione collegata", () => {
    const html = view();
    expect(html).toContain('aria-describedby="rdi-llm_topic_names-help"');
    expect(html).toContain('id="rdi-llm_topic_names-help"');
    expect(html).toContain('aria-describedby="rdi-sentiment_engine-help"');
    expect((html.match(/<label[^>]*for="rdi-llm_topic_names"/g) ?? []).length).toBe(1);
    const box = html.slice(html.indexOf('id="rdi-llm_topic_names"') - 200, html.indexOf('id="rdi-llm_topic_names-help"'));
    expect(box).not.toMatch(/>(Sì|No)</);
  });
  it("conferma della configurazione: tasto finché manca, esito quando c'è, non prima che la configurazione sia letta", () => {
    const html = view();
    expect(html).toMatch(/>Conferma la configurazione<\/button>/);
    expect(html).toContain("Valori predefiniti del profilo attivo: confermali per poter avviare il giro");
    expect(view({ draft: { ...full, opts: { sentiment_engine: "local" } } })).toContain("Valori modificati per questo giro");
    const ok = view({ draft: { ...full, configOk: true } });
    expect(ok).not.toMatch(/>Conferma la configurazione<\/button>/);
    expect(ok).toContain("Configurazione confermata");
    expect(view({ settings: null })).not.toContain("Conferma la configurazione");
  });
  it("tappe: configurazione per prima, poi dati, poi controllo; dati reali solo con i file della Banca", () => {
    const html = view();
    expect(html).toContain("3000 post etichettati");
    expect(html).toContain("Dati letti correttamente");
    expect(html).toContain("Configurazione del giro");
    expect(html).toContain('id="rdi-sentiment_engine"');
    expect(html).toContain('id="rdi-dati-reali"');
    expect(html).toContain("Negativo 50% (1500)");
    expect(html).toContain("Carte (800)");
    expect(html).not.toContain("Genera e carica");
    expect(html.indexOf("Imposta il giro")).toBeLessThan(html.indexOf("Configurazione del giro"));
    expect(html.indexOf("Configurazione del giro")).toBeLessThan(html.indexOf("Da dove arrivano i dati?"));
    expect(html.indexOf("Da dove arrivano i dati?")).toBeLessThan(html.indexOf("Controlla i dati e avvia"));
  });
  it("dati sintetici: generatore al posto dei file, niente «dati reali»", () => {
    const html = view({ draft: { ...emptyDraft(), source: "synthetic" }, preview: null });
    expect(html).toContain("Genera dati sintetici");
    expect(html).toContain("B · Excel");
    expect(html).toContain("Genera e carica");
    expect(html).toContain("Prova generale (A, B, C e Foundry spento)");
    expect(html).not.toContain("Training (etichettato)");
    expect(html).not.toContain('id="rdi-dati-reali"');
    expect(html).toContain("Genera i dati sintetici");
    const done = view({ draft: { ...full, source: "synthetic", label: "Dati sintetici A · seme 7" } });
    expect(done).toContain("Dati generati: Dati sintetici A · seme 7");
  });
  it("prima della scelta: configurazione e due strade, controllo in attesa", () => {
    const html = view({ draft: emptyDraft(), preview: null });
    expect(html).toContain("File della Banca");
    expect(html).toContain("Dati sintetici");
    expect((html.match(/type="radio"/g) ?? []).length).toBe(2);
    expect(html).not.toContain("checked");
    expect((html.match(/Disponibile dopo la scelta della tappa 2/g) ?? []).length).toBe(1);
    expect(html).toContain("Configurazione del giro");
    expect(html).not.toContain("Scegli file");
    expect(html).not.toContain("Genera e carica");
  });
  it("la conferma decade se si cambia un valore e resta se si cambia fonte", () => {
    const d = { ...full, configOk: true };
    expect(changeOption(d, "sentiment_engine", "local")).toMatchObject({ configOk: false, opts: { sentiment_engine: "local" } });
    expect(switchSource(d, "synthetic").configOk).toBe(true);
  });
  it("cambio di fonte: via i file dell'altra, dati reali secondo la fonte, nome automatico tolto", () => {
    const syn = { ...full, source: "synthetic" as const, golden: file("golden.csv"), label: "Dati sintetici A · seme 7" };
    const bank = switchSource(syn, "bank");
    expect([bank.train, bank.test, bank.taxonomy, bank.golden]).toEqual([null, null, null, null]);
    expect(bank.realData).toBe(true);
    expect(bank.label).toBe("");
    expect(switchSource({ ...bank, label: "Prova mia" }, "synthetic")).toMatchObject({ realData: false, label: "Prova mia", source: "synthetic" });
    expect(switchSource(bank, "bank")).toBe(bank);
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
    expect(blocked.indexOf("Giro con dati reali bloccato")).toBeLessThan(blocked.indexOf("Training (etichettato)"));
  });
  it("anteprima fallita: errore e «Rileggi»; senza anteprima né errore «Anteprima non disponibile»", () => {
    const failed = view({ preview: null, previewError: "Errore di rete" });
    expect(failed).toMatch(/role="alert"[^>]*>Errore di rete</);
    expect(failed).toMatch(/>Rileggi<\/button>/);
    expect(view({ preview: null })).toContain("Anteprima non disponibile");
    expect(view({ preview: null, previewBusy: true })).not.toContain("Anteprima non disponibile");
  });
  it("file della Banca senza file: invito a caricarli", () => {
    const html = view({ draft: { ...emptyDraft(), source: "bank" }, preview: null });
    expect(html).toContain("Carica training, test e tassonomia");
    expect((html.match(/Nessun file/g) ?? []).length).toBe(4);
    expect(html).not.toContain("✓");
  });
  it("giro già avviato: riepilogo in sola lettura", () => {
    const html = renderToStaticMarkup(<DataSummary run={run({ config: { sentiment_engine: "auto", topic_engine: "local", llm_model: "azure/gpt" } })} />);
    expect(html).toContain("training.xlsx");
    expect(html).toContain("azure/gpt");
    expect(html).toMatch(/>Dati reali<\/dt><dd>sì: solo deployment in zona UE</);
    expect(renderToStaticMarkup(<DataSummary run={run({ real_data: false })} />)).toMatch(/>Dati reali<\/dt><dd>no</);
  });
});

import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiCorrectionRow } from "@/api";
import { DeliveryView, VersionToggle, deliveryKpis, fileState, type DeliveryViewProps } from "./DeliveryStep";
import { counts, delivery } from "./testFixtures";

const noop = () => {};
const ROW: RdiCorrectionRow = { task: "sentiment", task_label: "Task 1 — sentiment", post_id: "p4", text: "Il mutuo? Una favola",
  model: "positivo", value: "negativo", model_label: "positivo", value_label: "negativo", note: "ironico", decided_by: "a@b.it",
  created_at: null };
const view = (over: Partial<DeliveryViewProps> = {}) => renderToStaticMarkup(
  <DeliveryView delivery={delivery()} corrections={[ROW]} version="corrected" onVersion={noop} onDownload={noop}
    onBackToReview={noop} loadError={null} onRetry={noop} downloading={new Set()} downloadError={null} updating={false} {...over} />);

describe("funzioni della Consegna", () => {
  it("indicatori per task: corretti, rivisti, casi incerti", () => {
    expect(deliveryKpis(counts())).toEqual([
      { task: "sentiment", label: "Sentiment", value: "1", hint: "corretti su 1 rivisti · 3 casi incerti" },
      { task: "topic", label: "Topic", value: "0", hint: "corretti su 0 rivisti · 2 casi incerti" },
      { task: "topic_modeling", label: "Topic modeling", value: "0", hint: "corretti su 0 rivisti · 1 casi incerti" }]);
  });
  it("stato del pulsante di un file: assente, in download, pronto", () => {
    const d = delivery({ files: ["predizioni_classificazione.csv"] });
    expect(fileState(d, "metodologia.pdf", new Set())).toEqual({ disabled: true, reason: "Non presente in questo giro" });
    expect(fileState(d, "predizioni_classificazione.csv", new Set(["predizioni_classificazione.csv", "metodologia.pdf"])))
      .toEqual({ disabled: true, reason: "Download in corso…" });
    expect(fileState(d, "predizioni_classificazione.csv", new Set(["metodologia.pdf"]))).toEqual({ disabled: false, reason: null });
  });
});

describe("passo Consegna", () => {
  it("scelta della versione: due pulsanti in un gruppo etichettato, uno premuto", () => {
    const html = renderToStaticMarkup(<VersionToggle version="model" onChange={noop} />);
    expect(html).toMatch(/role="group"[^>]*aria-labelledby="rdi-version-label"/);
    expect(html).toMatch(/id="rdi-version-label"[^>]*>Versione</);
    expect(html).toMatch(/aria-pressed="false"[^>]*>Con correzioni</);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Solo modello</);
  });
  it("indicatori, controlli §7 sulla versione con correzioni, registro, file", () => {
    const html = view();
    expect(html).toMatch(/Sentiment[\s\S]*?>1<[\s\S]*?corretti su 1 rivisti · 3 casi incerti/);
    expect(html).toContain("Controlli di formato (§7)");
    expect(html).toContain("Sulla versione con correzioni");
    expect((html.match(/>OK</g) ?? []).length).toBe(3);
    expect(html).toContain("Registro delle correzioni");
    expect(html).toContain("Entra nella documentazione metodologica.");
    expect(html).toContain(">Torna alla revisione<");
    expect(html).toContain("<caption class=\"sr-only\">Registro delle correzioni</caption>");
    expect([...html.matchAll(/<th scope="col"[^>]*>([^<]*)</g)].map((m) => m[1])).toEqual(["Post", "Task", "Modello", "Correzione", "Motivazione", "Autore", "Ora"]);
    expect(html).toMatch(/>p4<span class="sr-only"> — apri nella revisione<\/span>/);
    expect(html).toContain("<strong>negativo</strong>");
    expect(html).toContain(">ironico<");
    expect(html).toContain(">a@b.it<");
    for (const f of ["predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv", "metodologia.pdf"])
      expect(html).toMatch(new RegExp(`<button[^>]*>.*?${f.replace(".", "\\.")}</button>`));
    expect(html).not.toContain('disabled=""');
    expect(html).toContain("I file includono le decisioni della revisione; gli output dei modelli restano conservati.");
  });
  it("righe del registro con lo stesso post: entrambe presenti", () => {
    const html = view({ corrections: [ROW, { ...ROW, note: "seconda" }] });
    expect(html).toContain(">ironico<");
    expect(html).toContain(">seconda<");
  });
  it("registro vuoto: lo dice", () => {
    expect(view({ corrections: [] })).toContain("Nessuna correzione: i casi rivisti sono stati confermati, oppure non ce ne sono.");
  });
  it("solo modello: niente registro, lo dice", () => {
    const html = view({ version: "model", delivery: delivery({ version: "model" }) });
    expect(html).toContain("Sulla versione solo modello");
    expect(html).not.toContain("Registro delle correzioni");
    expect(html).not.toContain("Torna alla revisione");
    expect(html).toContain("Output dei modelli senza interventi: la metodologia lo dichiara.");
  });
  it("errori §7 e golden in evidenza", () => {
    const html = view({ delivery: delivery({ validation: [{ file: "predizioni_classificazione.csv", ok: false, errori: ["riga 3: topic sconosciuto"] }],
      golden: { sentiment_punti: 9.5, topic_punti: 8 } }) });
    expect(html).toMatch(/>Errori<[\s\S]*?predizioni_classificazione\.csv[\s\S]*?riga 3: topic sconosciuto/);
    expect(html).toContain("Punteggio sul golden: sentiment 9,5/10 · topic 8/10");
    expect(view({ delivery: delivery({ golden: { errore: "golden illeggibile" } }) })).toContain("golden illeggibile");
    expect(view({ delivery: delivery({ validation: [] }) })).toContain("Controlli non disponibili per questo giro");
  });
  it("file assente o in download: pulsante disattivato con il motivo collegato", () => {
    const html = view({ delivery: delivery({ files: ["predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv"] }),
      downloading: new Set(["predizioni_classificazione.csv"]) });
    const ids = [...html.matchAll(/disabled=""[^>]*aria-describedby="([^"]+)"/g)].map((m) => m[1]);
    expect(ids).toEqual(["rdi-file-reason-0", "rdi-file-reason-3"]);
    expect(html).toMatch(/id="rdi-file-reason-0"[^>]*>Download in corso…</);
    expect(html).toMatch(/id="rdi-file-reason-3"[^>]*>Non presente in questo giro</);
  });
  it("errore del download in evidenza", () => {
    expect(view({ downloadError: "Download non riuscito" })).toMatch(/role="alert"[^>]*>Download non riuscito</);
  });
  it("giro vecchio: solo i file originali, senza scelta né registro", () => {
    const html = view({ delivery: delivery({ available: false, message: "Questo giro è stato eseguito prima della revisione." }), corrections: [] });
    expect(html).toContain("Questo giro è stato eseguito prima della revisione. Si consegnano i file originali del giro.");
    expect(html).not.toContain("Solo modello");
    expect(html).not.toContain("Registro delle correzioni");
    expect(html).not.toContain("casi incerti");
    expect(html).toContain("Sui file originali del giro");
    expect(html).not.toContain("Sulla versione");
  });
  it("cambio di versione: la vista resta montata con i dati precedenti, occupata, con la nota", () => {
    const html = view({ version: "model", delivery: delivery(), updating: true });
    expect(html).toMatch(/^<div aria-busy="true"/);
    expect(html).toMatch(/role="status"[^>]*>Aggiornamento…</);
    expect(html).toMatch(/aria-pressed="true"[^>]*>Solo modello</);           // la scelta resta montata
    expect(html).toContain("Sulla versione con correzioni");                   // i dati mostrati sono ancora quelli
    expect(html).toContain("Registro delle correzioni");
    expect(view()).toMatch(/^<div aria-busy="false"/);
    expect(view()).not.toContain("Aggiornamento…");
  });
  it("caricamento ed errore", () => {
    expect(view({ delivery: null })).toMatch(/role="status" aria-label="Preparazione della consegna"/);
    const err = view({ delivery: null, loadError: "rete" });
    expect(err).toMatch(/role="alert"/);
    expect(err).toContain(">rete<");
    expect(err).toContain(">Riprova<");
  });
});

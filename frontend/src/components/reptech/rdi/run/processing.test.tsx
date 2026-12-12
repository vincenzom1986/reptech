import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ProcessingView } from "./ProcessingStep";
import { run } from "./testFixtures";

describe("passo Elaborazione", () => {
  it("in corso: righe per task, tre indicatori, registro", () => {
    const now = new Date("2026-12-17T09:10:00Z").getTime();
    const r = run({ status: "running", frac: 0.5, finished_at: null, stage: "task 2 — topic analysis: LLM", summary: null,
      live: { incerti: { sentiment: 3 }, llm: { chiamate: 120, errori: 2, secondi_medi: 1.4 } } });
    const html = renderToStaticMarkup(<ProcessingView run={r} now={now} />);
    expect(html).toMatch(/text-2xl[^>]*>10:00</);
    expect(html).toContain("stima residua ~10:00");
    expect(html).toContain("Casi incerti finora");
    expect(html).toContain("Task 1 · Sentiment");
    expect(html).toContain("Task 2 · Topic");
    expect(html).toContain("Task 3 · Topic modeling");
    expect(html).toContain("120");
    expect(html).toContain("2 errori · 1,4 s in media");
    expect(html).toContain("3 casi incerti");
    expect(html).toContain("task 2 — topic analysis: LLM");
    expect((html.match(/role="progressbar"/g) ?? []).length).toBe(3);
    expect(html).toContain('aria-valuenow="50"');
    expect(html).toContain("Task 1 — sentiment: 3 casi incerti segnati per la revisione");
  });
  it("registro a righe: un elemento per riga, log consultabile da tastiera", () => {
    const html = renderToStaticMarkup(<ProcessingView run={run({ log: ["uno", "due", "tre"] })} />);
    expect(html).toMatch(/<ol[^>]*role="log"[^>]*>/);
    const ol = html.match(/<ol[^>]*role="log"[^>]*>/)![0];
    expect(ol).toContain('aria-live="polite"');
    expect(ol).toContain('tabindex="0"');
    expect(ol).toContain('aria-label="Registro elaborazione"');
    expect(html).toContain("<li>uno</li><li>due</li><li>tre</li>");
    expect(html).not.toContain("<pre");
  });
  it("riga del task in corso: percentuale e chiamate LLM; task finito «Completato»", () => {
    const r = run({ status: "running", frac: 0.5, finished_at: null, summary: null,
      live: { incerti: {}, llm: { chiamate: 120, errori: 2, secondi_medi: 1.4 } } });
    const html = renderToStaticMarkup(<ProcessingView run={r} now={new Date("2026-12-17T09:10:00Z").getTime()} />);
    expect(html).toContain(">50%<");
    expect(html).toContain("120 chiamate · 2 errori");
    expect(html).toContain(">Completato<");
  });
  it("fallito: errore in evidenza", () => {
    const html = renderToStaticMarkup(<ProcessingView run={run({ status: "failed", error: "boom", frac: 0.3, summary: null })} />);
    expect(html).toContain("Il giro non è andato a buon fine: boom");
    expect(html).toContain('role="alert"');
  });
  it("interrotto: giro fermo; interruzione richiesta", () => {
    const stopped = renderToStaticMarkup(<ProcessingView run={run({ status: "cancelled", frac: 0.3, summary: null })} />);
    expect(stopped).toContain("giro fermo");
    expect(stopped).toContain("Giro interrotto");
    expect(renderToStaticMarkup(<ProcessingView run={run({ status: "failed", error: "x", frac: 0.3, summary: null })} />)).toContain("giro fermo");
    const req = renderToStaticMarkup(<ProcessingView run={run({ status: "cancel_requested", frac: 0.5, finished_at: null, summary: null })}
      now={new Date("2026-12-17T09:10:00Z").getTime()} />);
    expect(req).toContain("Interruzione richiesta…");
    expect(req).not.toContain("stima residua");
  });
  it("in coda e senza LLM", () => {
    const html = renderToStaticMarkup(<ProcessingView run={run({ status: "queued", started_at: null, finished_at: null, frac: 0,
      summary: null, live: { incerti: {}, llm: null } })} />);
    expect(html).toContain("In attesa del worker ML");
    expect(html).toContain("LLM non usato o non ancora chiamato");
  });
  it("l'errore del giro si vede anche quando lo stato non è «failed» (avvisi, annullamento)", () => {
    const warn = renderToStaticMarkup(<ProcessingView run={run({ error: "Giro completato con avvisi: vedere la validazione e il report" })} />);
    expect(warn).toMatch(/role="status"[^>]*>Giro completato con avvisi: vedere la validazione e il report</);
    const stop = renderToStaticMarkup(<ProcessingView run={run({ status: "cancelled", error: "Annullato dall'utente" })} />);
    expect(stop).toContain("Annullato dall&#x27;utente");
    const fail = renderToStaticMarkup(<ProcessingView run={run({ status: "failed", error: "boom" })} />);
    expect((fail.match(/boom/g) ?? []).length).toBe(1);
  });
});

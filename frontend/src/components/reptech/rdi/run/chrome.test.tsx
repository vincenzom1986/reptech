import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { BottomBar, StepScrollArea } from "./BottomBar";
import { RunHeader, runSubtitle } from "./RunHeader";
import { Stepper } from "./Stepper";
import { bottomBar } from "./steps";
import { run } from "./testFixtures";

const noop = () => {};

describe("intestazione del giro", () => {
  it("breadcrumb, nome, file e profilo, dati reali, stato, tempo, stepper", () => {
    const html = renderToStaticMarkup(<RunHeader run={run()} draftLabel="" step={2} onStep={noop} onBack={noop} />);
    expect(html).toContain("Classificazione testi");
    expect(html).toContain("Prova 17/12 – dataset Banca");
    expect(html).toContain("Training training.xlsx · test test.csv · tassonomia tassonomia.json · profilo Prova 17/12");
    expect(html).toContain("Dati reali");
    expect(html).toContain("Completato");
    expect(html).toContain("⏱ 18:42 dall&#x27;inizio");
    expect((html.match(/aria-current="step"/g) ?? []).length).toBe(1);
    for (const s of ["Dati", "Elaborazione", "Revisione", "Consegna"]) expect(html).toContain(s);
  });
  it("nuovo giro: titolo dalla bozza, niente stato né tempo", () => {
    const html = renderToStaticMarkup(<RunHeader run={null} draftLabel="" step={0} onStep={noop} onBack={noop} />);
    expect(html).toContain("Nuovo giro");
    expect(html).not.toContain("dall&#x27;inizio");
    expect(runSubtitle(run({ profile: null }))).toBe("Training training.xlsx · test test.csv · tassonomia tassonomia.json");
  });
});

describe("stepper", () => {
  it("non si salta avanti: senza giro solo «Dati» è apribile", () => {
    const html = renderToStaticMarkup(<Stepper current={0} run={null} onStep={noop} />);
    expect((html.match(/disabled=""/g) ?? []).length).toBe(3);
  });
  it("giro finito: tutti i passi apribili", () => {
    expect(renderToStaticMarkup(<Stepper current={3} run={run()} onStep={noop} />)).not.toContain('disabled=""');
  });
});

describe("barra in basso", () => {
  it("solo pulsanti: secondaria a sinistra, avanzamento a destra", () => {
    const html = renderToStaticMarkup(<BottomBar bar={bottomBar(3, run(), { canStart: true, busy: false })} onAction={noop} />);
    expect((html.match(/<button/g) ?? []).length).toBe(2);
    expect(html).toMatch(/^<footer[^>]*aria-label="Azioni del passo"/);
    expect(html.indexOf("Indietro")).toBeLessThan(html.indexOf("Scarica tutto (.zip)"));
    const start = renderToStaticMarkup(<BottomBar bar={bottomBar(0, null, { canStart: false, busy: false })} onAction={noop} />);
    expect(start).toMatch(/disabled=""[^>]*>Avvia elaborazione/);
  });
  it("area che scorre raggiungibile da tastiera ed etichettata", () => {
    const html = renderToStaticMarkup(<StepScrollArea label="Passo Dati">x</StepScrollArea>);
    expect(html).toContain('tabindex="0"');
    expect(html).toContain('aria-label="Passo Dati"');
  });
});

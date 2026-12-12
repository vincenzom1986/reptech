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
    expect(html).toMatch(/^<nav aria-label="Passi del giro"><ol/);
    expect(html).not.toContain('disabled=""');
    expect((html.match(/aria-disabled="true"/g) ?? []).length).toBe(3);
    expect(html).toContain('title="Si apre a giro completato"');
    expect(html).toContain("Si apre dopo l&#x27;avvio dell&#x27;elaborazione");
    const ids = [...html.matchAll(/aria-describedby="([^"]+)"/g)].map((m) => m[1]);
    expect(ids).toHaveLength(3);
    for (const id of ids) expect(html).toContain(`id="${id}"`);
  });
  it("giro finito: tutti i passi apribili", () => {
    const html = renderToStaticMarkup(<Stepper current={3} run={run()} onStep={noop} />);
    expect(html).not.toContain('disabled=""');
    expect(html).not.toContain("aria-disabled");
  });
});

describe("barra in basso", () => {
  it("solo pulsanti: secondaria a sinistra, avanzamento a destra", () => {
    const html = renderToStaticMarkup(<BottomBar bar={bottomBar(3, run(), { canStart: true, busy: false })} onAction={noop} />);
    expect((html.match(/<button/g) ?? []).length).toBe(2);
    expect(html).toMatch(/^<footer[^>]*role="region"[^>]*aria-label="Azioni del passo"/);
    expect(html).not.toContain("toolbar");
    expect(html.indexOf("Indietro")).toBeLessThan(html.indexOf("Scarica tutto (.zip)"));
    const start = renderToStaticMarkup(<BottomBar bar={bottomBar(0, null, { canStart: false, busy: false })} onAction={noop} />);
    expect(start).toMatch(/disabled=""[^>]*>Avvia elaborazione/);
  });
  it("il motivo di un pulsante disabilitato è visibile e collegato con aria-describedby", () => {
    const html = renderToStaticMarkup(<BottomBar bar={bottomBar(1, run({ status: "running" }), { canStart: true, busy: false })} onAction={noop} />);
    const id = html.match(/aria-describedby="([^"]+)"[^>]*>Vai alla revisione/)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`id="${id}"`);
    expect(html).toMatch(new RegExp(`id="${id}"[^>]*>Disponibile a giro completato<`));
    expect(renderToStaticMarkup(<BottomBar bar={bottomBar(2, run(), { canStart: true, busy: false })} onAction={noop} />))
      .not.toContain("aria-describedby");
  });
  it("area che scorre raggiungibile da tastiera ed etichettata", () => {
    const html = renderToStaticMarkup(<StepScrollArea label="Passo Dati">x</StepScrollArea>);
    expect(html).toContain('tabindex="0"');
    expect(html).toContain('aria-label="Passo Dati"');
  });
  it("area che scorre è il blocco di contenimento: gli sr-only non fanno scorrere la finestra", () => {
    const html = renderToStaticMarkup(<StepScrollArea label="Passo Dati">x</StepScrollArea>);
    expect(html).toMatch(/class="relative min-h-0 flex-1 overflow-y-auto/);
  });
});

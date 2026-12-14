import { afterEach, describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { setNavIntent, takeNavIntent } from "@/lib/navIntent";
import { RdiSection } from "../RdiSection";
import { RunListPage, RunTable, goldenText } from "./RunList";
import { run } from "./testFixtures";

const noop = () => {};
afterEach(() => { takeNavIntent("rt-rdi"); });

describe("elenco dei giri", () => {
  it("stato, data, file, casi incerti, golden; «Riprova» solo per i giri falliti", () => {
    const html = renderToStaticMarkup(<RunTable runs={[run(), run({ id: 8, label: null, status: "failed", summary: null })]}
      onOpen={noop} onDelete={noop} onRetry={noop} />);
    expect(html).toContain("Prova 17/12 – dataset Banca");
    expect(html).toContain("Giro n. 8");
    expect(html).toContain("Completato");
    expect(html).toContain("Fallito");
    expect(html).toContain("training.xlsx · test.csv");
    expect(html).toContain("6 casi incerti");
    expect((html.match(/>Riprova</g) ?? []).length).toBe(1);
    expect(goldenText(run({ summary: { ...run().summary!, golden: { sentiment_punti: 10, topic_punti: 9.5 } } }))).toBe("S 10 · T 9,5");
    expect(goldenText(run())).toBe("—");
  });
  it("«Elimina» di un giro in corso resta raggiungibile, non agisce e dice perché", () => {
    const html = renderToStaticMarkup(<RunTable runs={[run({ id: 9, status: "running" })]} onOpen={noop} onDelete={noop} onRetry={noop} />);
    expect(html).toMatch(/aria-disabled="true"[^>]*aria-describedby="rdi-del-reason-9"[^>]*>Elimina</);
    expect(html).toMatch(/id="rdi-del-reason-9"[^>]*>Interrompi il giro prima di eliminarlo</);
    expect(html).toMatch(/title="Interrompi il giro prima di eliminarlo"[^>]*>Elimina</);
  });
  it("pagina d'arrivo: elenco con «Nuovo giro»", () => {
    const html = renderToStaticMarkup(<RdiSection />);
    expect(html).toContain("Classificazione testi");
    expect(html).toContain("Nuovo giro");
    expect(html).not.toMatch(/<details[^>]*open/);
  });
  it("dopo l'avvio della prova generale l'elenco si apre sulla prova generale", () => {
    const html = renderToStaticMarkup(<RunListPage onOpen={noop} onNew={noop} showRehearsal />);
    expect(html).toMatch(/<details[^>]*open=""/);
  });
  it("da Modelli AI («new»): si apre direttamente il nuovo giro al passo Dati", () => {
    setNavIntent("rt-rdi", "new");
    const html = renderToStaticMarkup(<RdiSection />);
    expect(html).toContain("Avvia elaborazione");
    expect(html).toContain("Da dove arrivano i dati?");
    expect(html).toContain("Scegli da dove arrivano i dati");
    expect(html).toContain('aria-current="step"');
  });
  it("area di lavoro: l'area che scorre viene prima della barra, non la contiene", () => {
    setNavIntent("rt-rdi", "new");
    const html = renderToStaticMarkup(<RdiSection />);
    const area = html.indexOf('<section tabindex="0" aria-label="Passo Dati"');
    const bar = html.indexOf('<footer role="region" aria-label="Azioni del passo"');
    expect(area).toBeGreaterThan(-1);
    expect(bar).toBeGreaterThan(area);
    expect(html.slice(area, bar)).toMatch(/<\/section>$/);
  });

  it("con la valutazione del modello in produzione la pagina ha due schede; la prima è Classificazione testi", () => {
    const html = renderToStaticMarkup(<RdiSection production={<p>golden</p>} />);
    expect(html).toContain('role="tablist"');
    expect(html).toContain("Modello in produzione");
    expect(html).toContain("Nuovo giro");                    // aperta sui giri
    expect(html).not.toContain("golden");
    expect(renderToStaticMarkup(<RdiSection />)).not.toContain('role="tablist"');
  });
});

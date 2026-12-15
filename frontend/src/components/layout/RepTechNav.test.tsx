import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RepTechNav } from "./Sidebar";

const noop = () => {};

describe("menu RepTech nella barra laterale", () => {
  it("lo User vede solo Dashboard, aperto, con le analisi raggruppate", () => {
    const html = renderToStaticMarkup(<RepTechNav section="rt-home" onSection={noop} supervisor={false} hasProject />);
    expect(html).toContain("Dashboard");
    expect(html).toContain("Analisi");
    expect(html).toContain("Confronto social/news");
    expect(html).toContain('aria-current="page"');
    for (const hidden of ["Monitoraggio dei modelli", "Interscambio Flussi", "Amministrazione", "Acquisizione dati", "Utenti e ruoli"])
      expect(html).not.toContain(hidden);
  });

  it("il Supervisor vede i quattro gruppi; è aperto quello della voce attiva", () => {
    const html = renderToStaticMarkup(<RepTechNav section="rt-rdi" onSection={noop} supervisor hasProject />);
    for (const g of ["Dashboard", "Monitoraggio dei modelli", "Interscambio Flussi", "Amministrazione"]) expect(html).toContain(g);
    expect(html).toContain("Valutazione su dataset");
    expect(html).not.toContain("Classificazione testi");     // è una scheda dentro Valutazione su dataset
    expect(html).not.toContain("Upload dizionari");          // gruppo chiuso
    expect(html).not.toContain("Registro di sicurezza");
  });

  it("senza spazio di lavoro restano attive solo le voci dell'organizzazione", () => {
    const html = renderToStaticMarkup(<RepTechNav section="ai" onSection={noop} supervisor hasProject={false} />);
    const button = (label: string) => html.slice(html.lastIndexOf("<button", html.indexOf(`</svg> ${label}`)), html.indexOf(`</svg> ${label}`));
    expect(button("Acquisizione dati")).toContain('disabled=""');
    expect(button("Modelli AI")).not.toContain('disabled=""');
    expect(button("Utenti e ruoli")).not.toContain('disabled=""');
  });
});

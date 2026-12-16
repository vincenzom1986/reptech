import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiSummary } from "@/api";
import { Accuracy } from "./Accuracy";
import { run } from "./testFixtures";

const base = run().summary as RdiSummary;
const cls = (recall: number) => ({ precision: 80, recall, f1: 80, supporto: 10 });

describe("dove sbagliano i modelli", () => {
  it("giro vecchio, senza dettaglio: non mostra nulla", () => {
    expect(renderToStaticMarkup(<Accuracy summary={base} />)).toBe("");
  });
  it("mostra matrice, soli topic con errori e stabilità", () => {
    const html = renderToStaticMarkup(<Accuracy summary={{ ...base,
      sentiment: { punti_cv: 8.67, stima_prudente: { punti: 8 }, dettaglio: { n: 30,
        confusione: { negativo: { negativo: 9, neutro: 1, positivo: 0 }, neutro: { negativo: 3, neutro: 7, positivo: 0 }, positivo: { negativo: 0, neutro: 0, positivo: 10 } },
        per_classe: { negativo: cls(90), neutro: cls(70), positivo: cls(100) } } },
      topic_analysis: { punti_cv: 10, dettaglio: { n: 30, per_topic: [
        { topic: "Servizio e canali", supporto: 22, trovati: 12, mancati: 10, in_piu: 2, f1: 66.7 },
        { topic: "Mutui", supporto: 18, trovati: 18, mancati: 0, in_piu: 0, f1: 100 }] } },
      topic_modeling: { numero_topic: 14, stabilita: { prove: [{ seed: 43, topic: 16, outlier: 90, punti: 8.5, ari: 0.66 }] } } }} />);
    expect(html).toContain("Detto neutro");
    expect(html).toContain("con la stima prudente");
    expect(html).toContain("Servizio e canali");
    expect(html).not.toContain("Mutui");
    expect(html).toContain("1 topic su 2 senza errori");
    expect(html).toContain("16 gruppi");
  });
});

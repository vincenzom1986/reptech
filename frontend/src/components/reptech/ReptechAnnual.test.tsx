import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AnnualEntity, AnnualYear, ReptechAnnual as AnnualData } from "@/api";
import { NOT_IN_PERIMETER_TITLE, OctileTable } from "./ReptechAnnual";

// Niente jsdom nel progetto: si verifica il markup con il render server.
function ente(entity: string, name: string, octile: number | null): AnnualEntity {
  return { entity, name, category: null, posts: 1, interlocutions: 1, rapporti: 100_000, reclami: null, esposti: null,
    ricorsi_abf: null, finanziamenti: null, raccolta: null, has_stats: true, octile, posts_100k: 1,
    interlocutions_100k: 1, reclami_100k: null, esposti_100k: null, ricorsi_abf_100k: null, finanziamenti_100k: null,
    raccolta_100k: null };
}
function anno(entities: AnnualEntity[], notIn: string[] | undefined): AnnualYear {
  return { entities, medians: {}, correlations: {}, totals: { posts: 0, interlocutions: 0, entities_with_stats: 0 },
    ...(notIn ? { perimeter: { effective_from: null, entities: entities.length, not_in_perimeter: notIn } } : {}) };
}
const rows = (html: string) => html.split("</tbody>")[0].split("<tr>").slice(3);   // righe del corpo

describe("OctileTable", () => {
  it("enti fuori dal perimetro di un anno: cella «n.p.» con spiegazione e nota sotto la tabella", () => {
    const d: AnnualData = { year: 2026, years: [2024, 2025, 2026], available_years: [2024, 2025, 2026], by_year: {
      "2024": anno([ente("xyz", "Banca XYZ", 2), ente("old", "Vecchia SpA", 7)], ["new"]),
      "2025": anno([ente("xyz", "Banca XYZ", 7), ente("old", "Vecchia SpA", 4)], ["new"]),
      "2026": anno([ente("xyz", "Banca XYZ", 6), ente("new", "Nuova SpA", 2)], ["old"]),
    } };
    const html = renderToStaticMarkup(<OctileTable data={d} />);
    const r = rows(html);
    // enti dell'anno scelto, poi quelli presenti solo negli anni precedenti
    expect(r.map((x) => /<td[^>]*>([^<]+)<\/td>/.exec(x)?.[1])).toEqual(["Banca XYZ", "Nuova SpA", "Vecchia SpA"]);
    expect(r[1]).toContain(`title="${NOT_IN_PERIMETER_TITLE.replace("'", "&#x27;")}">n.p.</span>`);
    expect(r[1].match(/n\.p\./g)?.length).toBe(2 * 5);              // 2024 e 2025, ottile + 4 valori /100k
    expect(r[2].match(/n\.p\./g)?.length).toBe(5);                  // 2026
    expect(r[0]).not.toContain("n.p.");
    expect(html).toContain("n.p. = ente non nel perimetro del Dizionario Enti in vigore al 31/12 di quell&#x27;anno");
  });

  it("nessun ente fuori perimetro (o risposta senza perimetro): niente «n.p.» né nota", () => {
    const d: AnnualData = { year: 2025, years: [2023, 2024, 2025], available_years: [2025], by_year: {
      "2023": anno([], undefined), "2024": anno([], []), "2025": anno([ente("xyz", "Banca XYZ", 4)], []) } };
    const html = renderToStaticMarkup(<OctileTable data={d} />);
    expect(html).not.toContain("n.p.");
    expect(html).toContain(">4</span>");
  });
});

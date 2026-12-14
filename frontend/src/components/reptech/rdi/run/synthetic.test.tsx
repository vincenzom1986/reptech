import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RdiDataRow, RdiKit } from "@/api";
import { DataViewer, filterRows } from "./DataViewer";
import { SYNTHETIC_DEFAULTS, SyntheticCard, syntheticError } from "./Synthetic";
import { emptyDraft, kitDraft } from "./draft";
import { preview } from "./testFixtures";

const noop = () => {};
const rows: RdiDataRow[] = [
  { id: "1", testo: "Il mutuo è un incubo", sentiment: "negativo", topic: ["Mutui"] },
  { id: "2", testo: "Bellissima giornata al mare", sentiment: "positivo", topic: [] },
  { id: "3", testo: "La surroga è andata bene", sentiment: "positivo", topic: ["Mutui", "Surroga"] },
];
const testRows: RdiDataRow[] = rows.map((r) => ({ id: `t${r.id}`, testo: r.testo, sentiment: null, topic: null,
  sentiment_atteso: r.sentiment, topic_atteso: r.topic }));
const NONE = { q: "", sentiment: "", topic: "" };

describe("parametri dei dati sintetici", () => {
  it("i valori dei kit sono validi", () => expect(syntheticError(SYNTHETIC_DEFAULTS)).toBeNull());
  it.each([
    [{ n_train: 5 }, "20 a 5000"], [{ n_test: 6000 }, "20 a 5000"], [{ n_train: 1.5 }, "20 a 5000"], [{ seed: -1 }, "seme"],
    [{ negativo: 0, positivo: 0, neutro: 0 }, "mix"], [{ negativo: 120 }, "mix"], [{ fuori_tema: 0.95 }, "fuori tema"],
    [{ ironia: 1.2 }, "ironia"], [{ n_train: Number.NaN }, "20 a 5000"],
  ])("rifiuta %o", (patch, text) => {
    expect(syntheticError({ ...SYNTHETIC_DEFAULTS, ...patch })?.toLowerCase()).toContain(text);
  });
  it("il riquadro ha formato, quantità, mix, fuori tema, ironia, seme, coerenza e i pulsanti", () => {
    const html = renderToStaticMarkup(<SyntheticCard busy={false} onGenerate={noop} onRehearsal={noop} />);
    for (const t of ["Formato dei file", "Post di training", "Post di test", "Mix del sentiment", "Fuori tema", "Ironia fra i negativi",
      "Seme", "Nuovo seme", "Tono coerente con il tema", "Genera e carica", "Valori dei kit", "Prova generale"]) expect(html).toContain(t);
    expect(html).toMatch(/id="syn-coerente"[^>]*checked=""/);
    expect(html).toMatch(/value="300"/);
    expect(html).toMatch(/value="10"/);
  });
  it("durante un'operazione i pulsanti sono disattivati", () => {
    const html = renderToStaticMarkup(<SyntheticCard busy onGenerate={noop} onRehearsal={noop} />);
    expect((html.match(/<button[^>]*disabled=""/g) ?? []).length).toBeGreaterThanOrEqual(3);
  });
});

describe("bozza dai dati sintetici", () => {
  const kit: RdiKit = { variant: "B", label: "Dati sintetici B · seme 9", files: {} };
  it("prende il nome dei dati generati, ma non sovrascrive un nome scritto a mano", () => {
    expect(kitDraft(emptyDraft(), kit, kit.label).label).toBe("Dati sintetici B · seme 9");
    expect(kitDraft({ ...emptyDraft(), label: "Dati sintetici A · seme 1" }, kit, kit.label).label).toBe("Dati sintetici B · seme 9");
    expect(kitDraft({ ...emptyDraft(), label: "Mio giro" }, kit, kit.label).label).toBe("Mio giro");
    expect(kitDraft(emptyDraft(), kit).label).toBe("Kit di prova B");
  });
});

describe("dati completi", () => {
  it("filtra per testo o id, sentiment, topic e «senza topic»", () => {
    expect(filterRows(rows, "train", { ...NONE, q: "MUTUO" }).map((r) => r.id)).toEqual(["1"]);
    expect(filterRows(rows, "train", { ...NONE, q: "3" }).map((r) => r.id)).toEqual(["3"]);
    expect(filterRows(rows, "train", { ...NONE, sentiment: "positivo" }).map((r) => r.id)).toEqual(["2", "3"]);
    expect(filterRows(rows, "train", { ...NONE, topic: "Mutui" }).map((r) => r.id)).toEqual(["1", "3"]);
    expect(filterRows(rows, "train", { ...NONE, topic: "__nessuno__" }).map((r) => r.id)).toEqual(["2"]);
  });
  it("nel test filtra sulle etichette attese del golden", () => {
    expect(filterRows(testRows, "test", { ...NONE, sentiment: "negativo" }).map((r) => r.id)).toEqual(["t1"]);
    expect(filterRows(testRows, "test", { ...NONE, topic: "Surroga" }).map((r) => r.id)).toEqual(["t3"]);
  });
  it("mostra tutte le righe del training con conteggi, schede e filtri", () => {
    const p = preview();
    const html = renderToStaticMarkup(<DataViewer preview={{ ...p, train: { ...p.train!, righe_tutte: rows } }} />);
    expect(html).toContain("Dati completi");
    expect(html).toContain("3 post su 3");
    expect(html).toContain("La surroga è andata bene");
    expect(html).toContain("Mutui | Surroga");
    expect(html).toContain(">nessuno<");
    expect(html).toContain('role="tab"');
    expect(html).toContain("Filtra per topic");
    expect(html).not.toContain("Pagina 1 di");
  });
  it("pagine da 50 righe", () => {
    const p = preview();
    const many = Array.from({ length: 120 }, (_, i) => ({ id: `r${i}`, testo: `riga numero ${i}`, sentiment: "neutro", topic: [] }));
    const html = renderToStaticMarkup(<DataViewer preview={{ ...p, train: { ...p.train!, righe_tutte: many } }} />);
    expect(html).toContain("Pagina 1 di 3");
    expect(html).toContain("riga numero 49");
    expect(html).not.toContain("riga numero 50<");
  });
});

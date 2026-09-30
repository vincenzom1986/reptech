import { describe, expect, it } from "vitest";
import {
  confirmText, contentsText, deleteFlow, DeleteFlow, EMPTY_FILTERS, filtersError, filtersQuery, filtersText,
  monthsText, parseMonths,
} from "./retention";

describe("parseMonths", () => {
  it("vuoto = per tutta la durata del contratto", () => {
    expect(parseMonths("social_months", "  ")).toEqual({ value: null, error: null });
  });
  it("accetta interi da 1 a 120", () => {
    expect(parseMonths("social_months", "1").value).toBe(1);
    expect(parseMonths("news_months", " 120 ").value).toBe(120);
  });
  it("rifiuta con un messaggio italiano che nomina il campo", () => {
    for (const bad of ["0", "121", "1,5", "-3", "dodici", "12.0"]) {
      const r = parseMonths("news_months", bad);
      expect(r.error).toContain("«Articoli di stampa – mesi»");
      expect(r.error).toContain("tra 1 e 120");
    }
  });
});

describe("testi", () => {
  it("mesi e conteggi", () => {
    expect(monthsText(null)).toBe("per tutta la durata del contratto");
    expect(monthsText(1)).toBe("1 mese");
    expect(monthsText(24)).toBe("24 mesi");
    expect(contentsText(1200, 1)).toBe("1201 contenuti (1200 social, 1 articolo)");
    expect(contentsText(1, 0)).toBe("1 contenuto (1 social, 0 articoli)");
  });
  it("filtri: query, coerenza delle date, descrizione", () => {
    expect(filtersQuery(EMPTY_FILTERS)).toBe("");
    expect(filtersQuery({ kind: "news", date_from: "2025-01-01", date_to: "", entity: "xyz" }))
      .toBe("kind=news&date_from=2025-01-01&entity=xyz");
    expect(filtersError({ ...EMPTY_FILTERS, date_from: "2026-05-02", date_to: "2026-05-01" })).toContain("data iniziale");
    expect(filtersError({ ...EMPTY_FILTERS, date_from: "2026-05-01", date_to: "2026-05-01" })).toBeNull();
    expect(filtersText({ kind: "social", date_from: "2025-01-01", date_to: "2025-12-31", entity: "xyz" }, "Banca XYZ"))
      .toBe("contenuti social e interazioni digitali, dal 01/01/2025 al 31/12/2025, relativi all'ente Banca XYZ");
    expect(filtersText(EMPTY_FILTERS)).toBe("tutti i contenuti, di qualsiasi data");
  });
  it("il testo di conferma dichiara numero e irreversibilità", () => {
    const t = confirmText({ social: 3, news: 2, total: 5 }, "articoli di stampa");
    expect(t).toContain("5 contenuti (3 social, 2 articoli)");
    expect(t).toContain("irreversibile");
  });
});

describe("deleteFlow", () => {
  const counts = { social: 2, news: 1, total: 3 };
  it("conteggio → conferma → cancellazione → esito", () => {
    let s: DeleteFlow = { step: "idle" };
    s = deleteFlow(s, { type: "count" });
    expect(s.step).toBe("counting");
    s = deleteFlow(s, { type: "counted", counts });
    expect(s).toEqual({ step: "confirm", counts });
    s = deleteFlow(s, { type: "confirm" });
    expect(s).toEqual({ step: "deleting", counts });
    s = deleteFlow(s, { type: "cancel" });                 // durante la cancellazione non si annulla
    expect(s.step).toBe("deleting");
    s = deleteFlow(s, { type: "deleted", deleted: counts });
    expect(s).toEqual({ step: "done", deleted: counts });
  });
  it("annullare dalla conferma non cancella nulla", () => {
    const s = deleteFlow({ step: "confirm", counts }, { type: "cancel" });
    expect(s).toEqual({ step: "idle" });
    expect(deleteFlow(s, { type: "deleted", deleted: counts })).toEqual({ step: "idle" });
  });
  it("niente da cancellare → messaggio, nessuna conferma", () => {
    const s = deleteFlow({ step: "counting" }, { type: "counted", counts: { social: 0, news: 0, total: 0 } });
    expect(s.step).toBe("error");
  });
  it("la conferma senza conteggio non avvia la cancellazione", () => {
    expect(deleteFlow({ step: "idle" }, { type: "confirm" })).toEqual({ step: "idle" });
  });
});

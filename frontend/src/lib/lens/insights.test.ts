import { describe, expect, it } from "vitest";
import { autoInsights, type Insight } from "./insights";
import { defaultFilters, previousWindow } from "./filters";
import { row } from "./fixtures";

const days = { first: "2026-08-01", last: "2026-09-10" };
const text = (l: Insight[]) => l.map((i) => i.parts.map((p) => (typeof p === "string" ? p : p.b)).join("")).join(" | ");

const rows = [
  row({ d: "2026-09-05", s: "positive", t: ["Gusto"], pr: ["Eni"], p: "Instagram", a: "ann", r: 100, i: 9 }),
  row({ d: "2026-09-05", s: "positive", t: ["Gusto", "Prezzo"], pr: ["Eni"], p: "Instagram", a: "ann", r: 50, i: 2 }),
  row({ d: "2026-09-06", s: "neutral", t: ["Prezzo"], p: "Twitter", q: true }),
  row({ d: "2026-09-07", s: "negative", t: ["Prezzo"], pr: ["Eni"], p: "Twitter", a: "bob", media: true, reply: true, tu: "P1" }),
  row({ d: "2026-09-07", s: "negative", t: ["Prezzo"], p: "Twitter", a: "bob", reply: true, tu: "P1" }),
  row({ d: "2026-09-08", s: null, p: "Blog", media: true, r: 500 }),
  row({ d: "2026-08-25", s: "negative", p: "Twitter" }),
];
const f = { ...defaultFilters(days), from: "2026-09-01", to: "2026-09-10" };
const cur = rows.filter((r) => r.d >= f.from);
const prev = previousWindow(rows, f, days);
const parents = { P1: { a: "ente", x: "Il nostro nuovo prodotto", u: "" } };
const out = autoInsights(cur, prev, f, days, parents);

describe("autoInsights", () => {
  it("empty case: every section says there are no mentions", () => {
    const e = autoInsights([], prev, f, days, {});
    for (const k of Object.keys(e) as (keyof typeof e)[]) expect(e[k]).toEqual([{ parts: ["Nessuna mention con i filtri selezionati."] }]);
  });
  it("impatto is the single web-analytics line", () => {
    expect(out.impatto).toHaveLength(1);
    expect(out.impatto[0].parts).toEqual(["Dati di web analytics non disponibili: collega GA4 o Adobe, oppure importa l'export delle sessioni del sito, per vedere il confronto tra social e traffico."]);
  });
  it("sintesi has volumes, reach, sentiment net, peaks, themes, negatives", () => {
    const t = text(out.sintesi);
    expect(t).toContain("6 mention in 10 giorni (1 al giorno), reach stimata 650.");
    expect(t).toContain("Rispetto ai 10 giorni precedenti: +500%");
    expect(t).toContain("Sentiment netto 0% (33% positive, 33% negative)");
    expect(t).toContain("periodo precedente -100%");
    expect(t).toContain("Giorni di picco: sab 5 set (2) – soprattutto Eni; lun 7 set (2) – soprattutto Eni; dom 6 set (1)");
    expect(t).toContain("soprattutto Eni");
    expect(t).toContain("Temi principali: Prezzo (4), Gusto (2)");
    expect(t).toContain("Prodotti più citati: Eni (3)");
    expect(out.sintesi[1].parts.some((p) => typeof p === "object" && p.b === "6 mention")).toBe(true);
    expect(out.sintesi[1].rows).toHaveLength(6);
  });
  it("positivo / neutro / negativo", () => {
    expect(text(out.positivo)).toContain("2 positive (33%), reach 150, interazioni 11");
    expect(text(out.positivo)).toContain("Prodotti più apprezzati: Eni (2). Per Eni il sentiment netto è +33%");
    expect(text(out.positivo)).toContain("@ann su Instagram (9 interazioni");
    expect(text(out.neutro)).toContain("1 neutre (17%)");
    expect(text(out.neutro)).toContain("1 domande");
    expect(text(out.negativo)).toContain("2 negative (33%), periodo precedente 1");
    expect(text(out.negativo)).toContain("1 negative da media");
    expect(text(out.negativo)).toContain("Giorno con più negative: lun 7 set (2)");
    const none = autoInsights(cur.filter((r) => r.s !== "negative"), prev, f, days, {});
    expect(text(none.negativo)).toContain("Nessuna mention negativa");
  });
  it("neutro omits questions when no q flag", () => {
    const o = autoInsights(cur.map((r) => ({ ...r, q: undefined })), prev, f, days, {});
    expect(text(o.neutro)).not.toContain("domande");
  });
  it("conversazioni: threads need the parents map", () => {
    expect(text(out.conversazioni)).toContain('Post di @ente: 2 commenti (0 pos, 2 neg) – "Il nostro nuovo prodotto…"');
    expect(text(out.conversazioni)).toContain("Contenuto con più reach: autore n.d. su Blog (500)");
    expect(text(out.conversazioni)).toContain("2 articoli e mention media");
    const o = autoInsights(cur, prev, f, days, {});
    expect(text(o.conversazioni)).not.toContain("commenti");
  });
  it("community and trend", () => {
    expect(text(out.community)).toContain("Promoter più attivi: ann (2)");
    expect(text(out.community)).toContain("Detractor: 1 autori, 1 con più di una critica");
    expect(text(out.trend)).toContain("Confronto con i 10 giorni precedenti (22-31 agosto 2026): mention +500%, sentiment netto da -100% a 0%, negative da 1 a 2.");
    expect(text(out.trend)).toContain("settembre 2026: 6 mention, sentiment netto 0%, 2 negative.");
    const none = autoInsights(cur, { ...prev, has: false }, f, days, {});
    expect(none.trend[0].parts[0]).toContain("Non ci sono dati per il periodo precedente");
  });
});

describe("autoInsights: opening sentence of the Sintesi", () => {
  const mk = (pos: number, neg: number, neu: number, theme?: string) => {
    const t = theme ? [theme] : [];
    return [
      ...Array.from({ length: pos }, () => row({ d: "2026-09-05", s: "positive", t })),
      ...Array.from({ length: neg }, () => row({ d: "2026-09-06", s: "negative", t })),
      ...Array.from({ length: neu }, () => row({ d: "2026-09-07", s: "neutral", t })),
    ];
  };
  const first = (rs: ReturnType<typeof mk>) => {
    const fl = { ...defaultFilters(days), from: "2026-09-01", to: "2026-09-10" };
    return autoInsights(rs, previousWindow(rs, fl, days), fl, days, {}).sintesi[0];
  };
  const flat = (i: Insight) => i.parts.map((p) => (typeof p === "string" ? p : p.b)).join("");
  it("negative at least twice the positive: ratio and percentages, plus the top theme", () => {
    const i = first(mk(478, 1432, 6679, "Prezzo"));
    expect(flat(i)).toBe("Le negative superano le positive di circa 3,0 a 1 (17% contro 6%); il tema più citato è Prezzo");
    expect(i.rows).toHaveLength(478 + 1432);
  });
  it("negative more than positive but under 2x", () => {
    expect(flat(first(mk(10, 15, 75)))).toBe("Le negative superano le positive (15% contro 10%)");
  });
  it("positive more than negative", () => {
    expect(flat(first(mk(30, 10, 60)))).toBe("Le positive superano le negative (30% contro 10%)");
  });
  it("equal and non zero", () => {
    expect(flat(first(mk(10, 10, 80)))).toBe("Positive e negative sono in equilibrio (10% e 10%)");
  });
  it("no positive nor negative: no opening sentence", () => {
    expect(flat(first(mk(0, 0, 5)))).toContain("5 mention");
  });
});

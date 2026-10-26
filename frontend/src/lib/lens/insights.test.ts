import { describe, expect, it } from "vitest";
import { autoInsights, countWord, insightText, MAX_INSIGHTS, pctArticle, pick, PRIORITY, type Insight, type InsightSection } from "./insights";
import { CONV_TAB_INSIGHTS } from "./briefing";
import { defaultFilters, previousWindow, type LensFilters } from "./filters";
import { row } from "./fixtures";
import { neutralQuestions, topDays } from "./series";
import type { LensRow } from "./types";

const days = { first: "2026-08-01", last: "2026-09-10" };
const flat = insightText;
const text = (l: Insight[]) => l.map(flat).join(" | ");
const many = (n: number, o: (i: number) => Partial<LensRow>) => Array.from({ length: n }, (_, i) => row(o(i)));

const rows: LensRow[] = [
  // 12 positive: Eni, theme Gusto, Instagram, authors ann (8) / cri (4), spread on 4 days
  ...many(12, (i) => ({ d: `2026-09-0${1 + (i % 4)}`, s: "positive", t: ["Gusto"], pr: ["Eni"], p: "Instagram", a: i < 8 ? "ann" : "cri", r: 10, i: 2 })),
  // 10 negative: 6 on 7 Sept, 4 on 8 Sept; theme Prezzo; author bob; 5 from media; replies: 2 to P2 (parent not in the dataset), 4 to P1
  ...many(10, (i) => ({ d: i < 6 ? "2026-09-07" : "2026-09-08", s: "negative", t: ["Prezzo"], pr: i < 3 ? ["Eni"] : [], p: i < 5 ? "Blog" : "Twitter",
    a: "bob", media: i < 5, reply: i >= 4, tu: i >= 6 ? "P1" : i >= 4 ? "P2" : "" })),
  // 8 neutral: 3 questions about Eni; 6 from media
  ...many(8, (i) => ({ d: "2026-09-09", s: "neutral", t: ["Servizio"], pr: i < 3 ? ["Eni"] : [], q: i < 3, p: i < 6 ? "News" : "Twitter", media: i < 6 })),
  row({ d: "2026-09-10", s: null, p: "Blog", media: true, r: 500, a: "giornale" }),
  // previous window
  ...many(4, () => ({ d: "2026-08-25", s: "negative", p: "Twitter" })),
];
const f: LensFilters = { ...defaultFilters(days), from: "2026-09-01", to: "2026-09-10" };
const cur = rows.filter((r) => r.d >= f.from);
const prev = previousWindow(rows, f, days);
const parents = { P1: { a: "ente", x: "Il nostro nuovo prodotto", u: "" } };
const out = autoInsights(cur, prev, f, days, parents);
const noPrev = { rows: [], from: "", to: "", has: false };
const SECTIONS = Object.keys(PRIORITY) as (keyof typeof PRIORITY)[];
/** sentences that appear in more than one of the given boxes */
const shared = (lists: Insight[][]) => {
  const seen = new Map<string, number>();
  for (const l of lists) for (const t of new Set(l.map(flat))) seen.set(t, (seen.get(t) ?? 0) + 1);
  return [...seen].filter(([, n]) => n > 1).map(([t]) => t);
};
/** autoInsights on the rows that pass a Tema / Prodotto filter, as the workspace does */
const filtered = (extra: Partial<LensFilters>) => {
  const ff = { ...f, ...extra };
  const c = cur.filter((r) => (!ff.theme || r.t.includes(ff.theme)) && (!ff.brand || r.pr.includes(ff.brand)));
  return autoInsights(c, previousWindow(rows, ff, days), ff, days, parents);
};

describe("autoInsights: states", () => {
  it("empty case: every section says there are no mentions", () => {
    const e = autoInsights([], prev, f, days, {});
    for (const k of Object.keys(e) as (keyof typeof e)[]) expect(e[k]).toEqual([{ parts: ["Nessuna mention con i filtri selezionati."] }]);
  });
  it("impatto is the single web-analytics line", () => {
    expect(out.impatto).toHaveLength(1);
    expect(out.impatto[0].parts).toEqual(["Dati di web analytics non disponibili: collega GA4 o Adobe, oppure importa l'export delle sessioni del sito, per vedere il confronto tra social e traffico."]);
  });
  it("a sentiment with no mentions says so", () => {
    const none = autoInsights(cur.filter((r) => r.s !== "negative"), prev, f, days, {});
    expect(text(none.negativo)).toBe("Nessuna mention negativa nel periodo selezionato.");
  });
});

describe("autoInsights: the rule (max 3, priority order, no lists)", () => {
  it(`no box has more than ${MAX_INSIGHTS} sentences`, () => {
    for (const k of Object.keys(out) as InsightSection[]) expect(out[k].length).toBeLessThanOrEqual(MAX_INSIGHTS);
  });
  it("sentences follow the PRIORITY order of their section", () => {
    for (const k of SECTIONS) {
      const idx = out[k].map((i) => PRIORITY[k].indexOf(i.kind!));
      expect(idx.every((v) => v >= 0)).toBe(true);
      expect(idx).toEqual([...idx].sort((a, b) => a - b));
    }
  });
  it("Negativo: four candidates, the last one by priority (product) is cut", () => {
    expect(out.negativo.map((i) => i.kind)).toEqual(["picco", "media", "concentrazione"]);
    expect(text(out.negativo)).not.toContain("prodotto con più negative");
  });
  it("no sentence lists what bars, tiles or tables already show", () => {
    const all = Object.values(out).flat().map(flat).join(" | ");
    for (const banned of ["Temi principali", "Prodotti più citati", "Prodotti coinvolti", "Canali principali", "Dove si esprime",
      "Promoter più attivi:", "reach stimata", "mention in 10 giorni", "Mention positiva a maggiore impatto", "settembre 2026: "]) {
      expect(all).not.toContain(banned);
    }
  });
  it("Sintesi does not repeat the tiles: no mention count nor net sentiment alone, only in the comparison", () => {
    const t = text(out.sintesi);
    expect(t).not.toMatch(/\b31 mention\b/);
    expect(t).not.toMatch(/^Sentiment netto/);
    expect(out.sintesi.map((i) => i.kind)).toEqual(["rapporto", "confronto", "picco"]);
  });
  it("peaks: no date nor value of the chart caption («Picchi: …») is repeated", () => {
    const [d, rs] = topDays(cur, ["positive", "neutral", "negative"], 1)[0];
    const [dn, rn] = topDays(cur, ["negative"], 1)[0];
    const sintesiPeak = flat(out.sintesi.find((i) => i.kind === "picco")!);
    const negPeak = flat(out.negativo.find((i) => i.kind === "picco")!);
    for (const t of [sintesiPeak, negPeak]) expect(t).not.toMatch(/\b(lun|mar|mer|gio|ven|sab|dom) \d/);
    expect(sintesiPeak).not.toContain(`(${rs.length})`);
    expect(negPeak).not.toContain(`(${rn.length})`);
    // the rows behind the sentence are the ones of the caption's peak day
    expect(out.sintesi.find((i) => i.kind === "picco")!.rows!.every((r) => r.d === d)).toBe(true);
    expect(out.negativo.find((i) => i.kind === "picco")!.rows!.every((r) => r.d === dn && r.s === "negative")).toBe(true);
  });
  it("peaks: no sentence when the peak day holds less than 10% (or less than twice the daily average)", () => {
    const flatDays = many(20, (i) => ({ d: `2026-09-${String(1 + (i % 10)).padStart(2, "0")}`, s: "negative" }));
    const o = autoInsights(flatDays, noPrev, f, days, {});
    expect(o.sintesi.some((i) => i.kind === "picco")).toBe(false);
    expect(o.negativo.some((i) => i.kind === "picco")).toBe(false);
  });
  it("every sentence kept has its rows for «vedi mention →» (only the missing-previous note has none)", () => {
    const np = autoInsights(cur, noPrev, f, days, parents);
    for (const o of [out, np]) {
      for (const i of Object.values(o).flat().filter((x) => x.kind)) {
        if (i.kind === "senza-precedente") expect(i.rows).toBeUndefined();
        else expect(i.rows?.length).toBeGreaterThan(0);
      }
    }
  });
});

describe("autoInsights: no sentence on two tabs", () => {
  const conv = Object.values(CONV_TAB_INSIGHTS).map((k) => out[k]);
  const sent = (["positivo", "neutro", "negativo"] as const).map((k) => out[k]);
  it("the check catches a sentence shown on two boxes", () => {
    expect(shared([[out.sintesi[0]], [out.sintesi[0], out.negativo[0]]])).toEqual([flat(out.sintesi[0])]);
  });
  it("Conversazioni: all four tabs have a sentence, none shared", () => {
    expect(conv.every((l) => l.length > 0)).toBe(true);
    expect(shared(conv)).toEqual([]);
  });
  it("Sentiment: all three tabs have a sentence, none shared", () => {
    expect(sent.every((l) => l.length > 0)).toBe(true);
    expect(shared(sent)).toEqual([]);
  });
});

describe("pick", () => {
  const i = (t: string): Insight => ({ parts: [t], rows: [row()] });
  it("orders by priority, skips missing kinds, cuts at MAX_INSIGHTS, stamps the kind", () => {
    const got = pick(["picco", "media", "concentrazione", "prodotto"], { prodotto: i("D"), media: i("B"), picco: null, concentrazione: i("C"), confronto: i("X") });
    expect(got.map(flat)).toEqual(["B", "C", "D"]);
    expect(got.map((x) => x.kind)).toEqual(["media", "concentrazione", "prodotto"]);
    expect(pick(["picco", "media", "concentrazione", "prodotto"], { picco: i("A"), media: i("B"), concentrazione: i("C"), prodotto: i("D") })).toHaveLength(MAX_INSIGHTS);
  });
});

describe("Italian agreement", () => {
  it("countWord: singular for 1, plural otherwise, thousands with the dot", () => {
    expect(countWord(1, "commento", "commenti")).toBe("1 commento");
    expect(countWord(0, "commento", "commenti")).toBe("0 commenti");
    expect(countWord(1, "positiva", "positive")).toBe("1 positiva");
    expect(countWord(2500, "negativo", "negativi")).toBe("2.500 negativi");
  });
  it("pctArticle: «l'» before 8…, 11 and 1", () => {
    expect(pctArticle("81%")).toBe("l'");
    expect(pctArticle("8%")).toBe("l'");
    expect(pctArticle("11%")).toBe("l'");
    expect(pctArticle("1%")).toBe("l'");
    expect(pctArticle("60%", true)).toBe("Il ");
    expect(pctArticle("18%")).toBe("il ");
    expect(pctArticle("100%")).toBe("il ");
  });
  it("a thread with one reply says «1 commento», «1 negativo», «0 positivi»", () => {
    const o = autoInsights([row({ s: "negative", reply: true, tu: "X" })], noPrev, f, days, {});
    expect(text(o.risposte)).toContain("1 commento, il 100% delle risposte del periodo (1 negativo, 0 positivi)");
  });
});

describe("autoInsights: what each box says", () => {
  it("Sintesi: comparison in words, share of the peak day with its cause", () => {
    const t = text(out.sintesi);
    expect(t).toContain("Rispetto ai 10 giorni precedenti (22-31 agosto 2026): mention +675%, sentiment netto da -100% a +9%.");
    expect(t).toContain("Il giorno di picco raccoglie da solo il 26% delle mention del periodo (soprattutto Eni).");
  });
  it("Sintesi without a previous window: no comparison (not filled up)", () => {
    expect(autoInsights(cur, noPrev, f, days, {}).sintesi.map((i) => i.kind)).toEqual(["rapporto", "picco"]);
  });
  it("Positivo: most liked product with its net sentiment on all its mentions, then the theme that holds the positives", () => {
    expect(text(out.positivo)).toBe("Eni è il prodotto più apprezzato (12 positive); il suo sentiment netto su tutte le mention è +60%. | Le positive si concentrano sul tema Gusto: 12 su 12 (100%).");
  });
  it("product balance needs at least 10 mentions of the product", () => {
    // Eni left on 4 positive + 3 negative + 2 neutral = 9 mentions
    let neutralEni = 0;
    const few = cur.map((r) => {
      if (r.pr.includes("Eni") && r.s === "positive" && r.a === "ann") return { ...r, pr: [] };
      if (r.pr.includes("Eni") && r.s === "neutral" && neutralEni++ === 0) return { ...r, pr: [] };
      return r;
    });
    expect(few.filter((r) => r.pr.includes("Eni"))).toHaveLength(9);
    expect(autoInsights(few, prev, f, days, parents).positivo.some((i) => i.kind === "prodotto")).toBe(false);
  });
  it("Neutro: the questions come from the same source as the tile (neutral + flag), with the same total", () => {
    const o = autoInsights([...cur, row({ d: "2026-09-09", s: "negative", q: true, pr: ["Eni"] })], prev, f, days, parents);
    const n = neutralQuestions(cur).length;
    expect(text(o.neutro)).toBe(`Le domande degli utenti riguardano soprattutto Eni (3 su ${n}).`);
    expect(autoInsights(cur.map((r) => ({ ...r, q: undefined })), prev, f, days, {}).neutro).toEqual([]);
  });
  it("Negativo: share of the peak day, media negatives about one theme (opening that theme's rows), concentration", () => {
    expect(text(out.negativo)).toBe("Il 60% delle negative cade in un solo giorno. | Le negative dai media (news, blog, forum) parlano soprattutto di Prezzo (5 su 5). | Le negative si concentrano sul tema Prezzo: 10 su 10 (100%).");
    const m = out.negativo.find((i) => i.kind === "media")!;
    expect(m.rows!.every((r) => r.media && r.s === "negative" && r.t.includes("Prezzo"))).toBe(true);
  });
  it("Negativo: «soprattutto di X» only when X holds at least 40% of the media negatives; it opens only X's rows", () => {
    const mixed = [...many(3, () => ({ s: "negative", media: true, t: ["A"] })), ...many(2, () => ({ s: "negative", media: true, t: ["B"] })),
      ...many(5, () => ({ s: "negative", media: true, t: ["C"] }))];
    // A 3, B 2, C 5 of 10: C holds 50%
    const o = autoInsights(mixed, noPrev, f, days, {});
    const m = o.negativo.find((i) => i.kind === "media")!;
    expect(flat(m)).toContain("soprattutto di C (5 su 10)");
    expect(m.rows).toHaveLength(5);
    // A, B, C 3 each and D 1: the top theme holds 30%
    const spread = (["A", "A", "A", "B", "B", "B", "C", "C", "C", "D"] as const).map((t) => row({ s: "negative", media: true, t: [t] }));
    expect(autoInsights(spread, noPrev, f, days, {}).negativo.some((i) => i.kind === "media")).toBe(false);
  });
  it("Negativo: a theme under 40% of the negatives is not a concentration", () => {
    const spread = [row({ s: "negative", t: ["A"] }), row({ s: "negative", t: ["B"] }), row({ s: "negative", t: ["C"] })];
    expect(autoInsights(spread, noPrev, f, days, {}).negativo.some((i) => i.kind === "concentrazione")).toBe(false);
  });
  it("Conversazioni tabs: reach share, largest thread, media against social, promoter and detractor", () => {
    expect(text(out.rilevanti)).toBe("Il contenuto con più reach (@giornale su Blog, 500) vale da solo l'81% della reach del periodo.");
    expect(text(out.risposte)).toBe("La conversazione più ampia è sotto il post di @ente: 4 commenti, il 67% delle risposte del periodo (4 negativi, 0 positivi).");
    expect(text(out.media)).toBe("Le mention dai media hanno sentiment netto -100%, contro +41% dei social.");
    expect(text(out.community)).toBe("I 2 promoter più attivi (@ann e @cri) firmano il 100% delle mention positive. | Detractor: 1 autore, 1 con più di una critica.");
  });
  it("Risposte: the largest thread is the first row of the table, also without its parent post («autore n.d.»)", () => {
    const rs = [...many(5, () => ({ s: "negative", reply: true, tu: "ORPHAN" })), ...many(2, () => ({ s: "positive", reply: true, tu: "P1" }))];
    const o = autoInsights(rs, noPrev, f, days, parents);
    expect(text(o.risposte)).toBe("La conversazione più ampia è sotto il post di autore n.d.: 5 commenti, il 71% delle risposte del periodo (5 negativi, 0 positivi).");
    expect(o.risposte[0].rows).toHaveLength(5);
  });
  it("Media: needs at least 10 mentions from media", () => {
    const o = autoInsights(cur.filter((r) => !r.media || r.s === "negative"), prev, f, days, parents); // 5 media left
    expect(o.media).toEqual([]);
  });
  it("Tema / Prodotto filter: no sentence that only restates the filter", () => {
    const t = filtered({ theme: "Prezzo" });
    expect(Object.values(t).flat().map(flat).join(" | ")).not.toContain("si concentrano sul tema Prezzo");
    expect(text(t.negativo)).not.toContain("soprattutto di Prezzo");
    const b = filtered({ brand: "Eni" });
    expect(Object.values(b).flat().map(flat).join(" | ")).not.toMatch(/Eni è il prodotto/);
    // Neutro: the questions fall back to their theme instead of naming the filtered product
    expect(text(b.neutro)).toBe("Le domande degli utenti riguardano soprattutto Servizio (3 su 3).");
  });
  it("Trend: the comparison; the note when there is no previous window, or it is empty", () => {
    expect(text(out.trend)).toBe("Confronto con i 10 giorni precedenti (22-31 agosto 2026): mention +675%, sentiment netto da -100% a +9%, negative da 4 a 10.");
    for (const p of [noPrev, { ...prev, rows: [] }]) {
      const none = autoInsights(cur, p, f, days, {});
      expect(none.trend.map((i) => i.kind)).toEqual(["senza-precedente"]);
      expect(flat(none.trend[0])).toContain("Non ci sono dati per il periodo precedente");
    }
  });
});

describe("Trend: the most critical month", () => {
  const month = (d: string, neg: number, other: number) => [
    ...many(neg, () => ({ d, s: "negative" })), ...many(other, () => ({ d, s: "positive" })),
  ];
  const fl = { ...defaultFilters(days), from: "2026-07-01", to: "2026-09-10" };
  const trend = (rs: LensRow[]) => autoInsights(rs, noPrev, fl, days, {}).trend;
  it("compares only the months with at least 10 mentions, and says so", () => {
    // July has 4 mentions (all negative): left out, it would otherwise be "the most critical"
    const t = trend([...month("2026-07-10", 4, 0), ...month("2026-08-10", 2, 10), ...month("2026-09-05", 6, 6)]);
    expect(t.map((i) => i.kind)).toEqual(["mese", "senza-precedente"]);
    expect(flat(t[0])).toBe("Tra i mesi con almeno 10 mention, il più critico è settembre 2026: 50% di negative, contro 17% negli altri.");
    expect(t[0].rows).toHaveLength(6);
  });
  it("no sentence with fewer than 2 valid months", () => {
    expect(trend([...month("2026-08-10", 4, 0), ...month("2026-09-05", 6, 6)]).some((i) => i.kind === "mese")).toBe(false);
  });
  it("no sentence when the others are as critical (no real difference)", () => {
    expect(trend([...month("2026-08-10", 5, 5), ...month("2026-09-05", 5, 5)]).some((i) => i.kind === "mese")).toBe(false);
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
  const sint = (rs: ReturnType<typeof mk>) => {
    const fl = { ...defaultFilters(days), from: "2026-09-01", to: "2026-09-10" };
    return autoInsights(rs, previousWindow(rs, fl, days), fl, days, {}).sintesi;
  };
  const first = (rs: ReturnType<typeof mk>) => sint(rs)[0];
  it("negative at least twice the positive: ratio and percentages (the top theme is left to the bars)", () => {
    const i = first(mk(478, 1432, 6679, "Prezzo"));
    expect(flat(i)).toBe("Le negative superano le positive di circa 3,0 a 1 (17% contro 6%).");
    expect(i.kind).toBe("rapporto");
    expect(i.rows).toHaveLength(478 + 1432);
  });
  it("negative more than positive but under 2x", () => {
    expect(flat(first(mk(10, 15, 75)))).toBe("Le negative superano le positive (15% contro 10%).");
  });
  it("positive more than negative", () => {
    expect(flat(first(mk(30, 10, 60)))).toBe("Le positive superano le negative (30% contro 10%).");
  });
  it("equal and non zero", () => {
    expect(flat(first(mk(10, 10, 80)))).toBe("Positive e negative sono in equilibrio (10% e 10%).");
  });
  it("no positive nor negative: no opening sentence", () => {
    expect(sint(mk(0, 0, 5)).some((i) => i.kind === "rapporto")).toBe(false);
  });
});

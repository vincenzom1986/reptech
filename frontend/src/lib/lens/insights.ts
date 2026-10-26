import { formatDay, formatMonthIt, formatRangeIt } from "../dateIt";
import type { LensOwner, LensParent, LensRow } from "./types";
import type { Days, LensFilters, PrevWindow } from "./filters";
import { spanDays } from "./filters";
import { net, pct, ranked, sc } from "./core";
import { formatInt } from "../formatNumber";
import { byMonth, monthsOf, neutralQuestions, people, threads, topDays } from "./series";

// Automatic "Insight" sentences per section (VeraLab autoInsights), recomputed on every filter change.
// Rule (redesign, phase D): at most MAX_INSIGHTS sentences per box, and only sentences that say WHY or compare
// (change vs the previous window, peak, concentration, negative/positive ratio, social vs media).
// Plain lists of what bars, tiles and tables already show are not written. PRIORITY fixes the order per section.

export type InsightPart = string | { b: string };
/** what a sentence says; PRIORITY orders the kinds of every section */
export type InsightKind =
  | "rapporto" | "confronto" | "picco" | "concentrazione" | "prodotto" | "media"
  | "domande" | "conversazione" | "reach" | "promoter" | "detractor" | "mese" | "senza-precedente";
export interface Insight {
  /** text parts; { b } is bold */
  parts: InsightPart[];
  /** rows behind the sentence: the UI shows "vedi mention →" which opens the drawer with them */
  rows?: LensRow[];
  /** drawer title for those rows */
  title?: string;
  /** what the sentence says (absent on state messages such as "Nessuna mention…") */
  kind?: InsightKind;
}
/** one key per Insight box: Sentiment has one per tab, Conversazioni one per tab (community = Promoter e detractor) */
export type InsightSection =
  | "sintesi" | "positivo" | "neutro" | "negativo"
  | "rilevanti" | "risposte" | "media" | "community" | "trend" | "impatto";

/** at most this many sentences in an Insight box */
export const MAX_INSIGHTS = 3;
/** order of the sentences per section; a kind missing from the data is skipped, then the list is cut at MAX_INSIGHTS */
export const PRIORITY: Record<Exclude<InsightSection, "impatto">, InsightKind[]> = {
  sintesi: ["rapporto", "confronto", "picco"],
  positivo: ["prodotto", "concentrazione"],
  neutro: ["domande"],
  negativo: ["picco", "media", "concentrazione", "prodotto"],
  rilevanti: ["reach"],
  risposte: ["conversazione"],
  media: ["media"],
  community: ["promoter", "detractor"],
  trend: ["confronto", "mese", "senza-precedente"],
};

const SECTIONS: InsightSection[] = ["sintesi", "positivo", "neutro", "negativo", "rilevanti", "risposte", "media", "community", "trend", "impatto"];
const B = (t: string): InsightPart => ({ b: t });
const fmt = formatInt;
const NO_ROWS = "Nessuna mention con i filtri selezionati.";
const IMPATTO = "Dati di web analytics non disponibili: collega GA4 o Adobe, oppure importa l'export delle sessioni del sito, per vedere il confronto tra social e traffico.";
const OTHER = ["altro", "Altro"];
/** a theme/product "concentrates" a group when it holds at least this share of it, and at least CONC_MIN rows */
const CONC_SHARE = 0.4;
const CONC_MIN = 2;
/** a month needs this many mentions before its share of negatives means something */
const MONTH_MIN = 10;
/** media net sentiment and a product's net sentiment need this many mentions */
const MIN_BASE = 10;
/** a peak day is worth a sentence when it holds at least this share of the period (and twice the daily average) */
const PEAK_SHARE = 0.1;

const ins = (parts: InsightPart[], rows?: LensRow[], title?: string): Insight => ({ parts, rows, title });
const signed = (v: number) => `${v > 0 ? "+" : ""}${v}%`;
const who = (a: string) => (a ? `@${a}` : "autore n.d.");
/** Italian agreement: countWord(1, "commento", "commenti") → "1 commento"; countWord(2, …) → "2 commenti" */
export function countWord(n: number, one: string, many: string): string {
  return `${fmt(n)} ${n === 1 ? one : many}`;
}
/** Italian article before a percentage: "il 60%", but "l'80%", "l'11%", "l'1%" (otto, undici, uno start with a vowel) */
export function pctArticle(p: string, capital = false): string {
  const n = parseInt(p, 10);
  const el = p.startsWith("8") || n === 1 || n === 11;
  return el ? (capital ? "L'" : "l'") : (capital ? "Il " : "il ");
}
/** the sentence as plain text (for accessible names) */
export const insightText = (i: Insight): string => i.parts.map((p) => (typeof p === "string" ? p : p.b)).join("");
const names = (l: string[]) => (l.length < 2 ? l.join("") : `${l.slice(0, -1).join(", ")} e ${l[l.length - 1]}`);

/** the sentences of a section in PRIORITY order, cut at MAX_INSIGHTS */
export function pick(order: InsightKind[], found: Partial<Record<InsightKind, Insight | null>>): Insight[] {
  const out: Insight[] = [];
  for (const k of order) {
    const i = found[k];
    if (i) out.push({ ...i, kind: k });
  }
  return out.slice(0, MAX_INSIGHTS);
}

export function autoInsights(
  rows: LensRow[], prev: PrevWindow, f: LensFilters, days: Days, parents: Record<string, LensParent>, owners: LensOwner[] = [],
): Record<InsightSection, Insight[]> {
  const O = {} as Record<InsightSection, Insight[]>;
  if (!rows.length) {
    for (const k of SECTIONS) O[k] = [ins([NO_ROWS])];
    return O;
  }
  const from = f.from || days?.first || rows.reduce((m, r) => (r.d < m ? r.d : m), rows[0].d);
  const to = f.to || days?.last || rows.reduce((m, r) => (r.d > m ? r.d : m), rows[0].d);
  const ctx: Ctx = { rows, prev, parents, owners, f, nd: Math.max(1, spanDays(from, to)), n: rows.length, c: sc(rows) };
  O.sintesi = sintesi(ctx);
  O.positivo = positivo(ctx);
  O.neutro = neutro(ctx);
  O.negativo = negativo(ctx);
  O.rilevanti = rilevanti(ctx);
  O.risposte = risposte(ctx);
  O.media = media(ctx);
  O.community = community(ctx);
  O.trend = trend(ctx);
  O.impatto = [ins([IMPATTO])];
  return O;
}

interface Ctx {
  rows: LensRow[]; prev: PrevWindow; parents: Record<string, LensParent>; owners: LensOwner[];
  /** active filters: a sentence that only restates the theme/product filter is not written */
  f: LensFilters;
  nd: number; n: number; c: ReturnType<typeof sc>;
}

function dvOf(x: Ctx): number | null {
  return x.prev.has && x.prev.rows.length ? Math.round((100 * (x.n - x.prev.rows.length)) / x.prev.rows.length) : null;
}
const before = (nd: number) => (nd === 1 ? "il giorno precedente" : `i ${nd} giorni precedenti`);
const vsBefore = (nd: number) => (nd === 1 ? "Rispetto al giorno precedente" : `Rispetto ai ${nd} giorni precedenti`);

/** the top value of `key` in `group` when it holds a large share of it (and is not just the active filter), else undefined */
function dominant(group: LensRow[], key: "t" | "pr", filter: string): [string, LensRow[]] | undefined {
  const top = ranked(group, key, OTHER)[0];
  if (!top || top[0] === filter || top[1].length < CONC_MIN || top[1].length / group.length < CONC_SHARE) return undefined;
  return top;
}

/** "the <what> concentrate on theme X" when one theme holds a large share of the group, else null */
function concentration(group: LensRow[], what: string, f: LensFilters): Insight | null {
  const top = dominant(group, "t", f.theme);
  if (!top) return null;
  return ins([
    `Le ${what} si concentrano sul tema `, B(top[0]), `: ${fmt(top[1].length)} su ${fmt(group.length)} (${pct(top[1].length, group.length)}).`,
  ], top[1], `${what[0].toUpperCase()}${what.slice(1)} · ${top[0]}`);
}

/** the product with most rows in `group`, with its net sentiment over ALL its mentions (not shown by the bars) */
function productBalance(x: Ctx, group: LensRow[], label: string, one: string, many: string): Insight | null {
  const top = ranked(group, "pr")[0];
  // with the Prodotto filter on that product, "it is the most liked product" is obvious
  if (!top || top[0] === x.f.brand) return null;
  const mine = x.rows.filter((r) => r.pr.includes(top[0]));
  if (mine.length < MIN_BASE) return null;
  const all = sc(mine);
  return ins([
    B(top[0]), ` è il prodotto ${label} (${countWord(top[1].length, one, many)}); il suo sentiment netto su tutte le mention è `, B(net(all.positive, all.negative)), ".",
  ], top[1], `${many[0].toUpperCase()}${many.slice(1)} · ${top[0]}`);
}

/** "one day holds X% of <what>" when the day the chart caption calls the peak holds at least PEAK_SHARE of the group
 *  and twice the daily average. Date and value are not repeated: the chart caption below shows them. */
function peakShare(x: Ctx, group: LensRow[], series: ("positive" | "neutral" | "negative")[]): { day: string; rows: LensRow[]; share: number } | null {
  const top = topDays(group, series, 2);
  if (top.length < 2) return null;
  const [day, rs] = top[0];
  const share = rs.length / group.length;
  return share >= PEAK_SHARE && share >= 2 / x.nd ? { day, rows: rs, share } : null;
}

/* Sintesi: tiles show mention/net sentiment/reach/interactions (with deltas), the balance bar the split, the bars themes
 * and channels, the chart caption the peak days. Kept: the negative/positive ratio (opening line), the comparison in words,
 * the share of the peak day with its cause (no date: the caption has it).
 * Dropped: the volume+reach sentence (tiles), the net sentiment sentence (tile), «Temi principali / Prodotti più citati»
 * (bars), the concentration of negatives (Sentiment · Negativo says it). */
function sintesi(x: Ctx): Insight[] {
  const { rows, prev, nd, n, c } = x;
  const dv = dvOf(x);
  const pc = prev.has ? sc(prev.rows) : null;
  const peak = peakShare(x, rows, ["positive", "neutral", "negative"]);
  const why = (d: string): string => {
    const rs = rows.filter((r) => r.d === d);
    const t1 = threads(rs, x.parents).find((t) => t.parent);
    if (t1 && t1.rows.length >= 10 && t1.parent) return `post di ${who(t1.parent.a)}: "${t1.parent.x.slice(0, 70)}…"`;
    const p1 = ranked(rs, "pr")[0];
    return p1 ? `soprattutto ${p1[0]}` : "";
  };
  return pick(PRIORITY.sintesi, {
    rapporto: opening(c, n, rows.filter((r) => r.s === "positive"), rows.filter((r) => r.s === "negative")),
    confronto: dv !== null && pc ? ins([
      `${vsBefore(nd)} (${formatRangeIt(prev.from, prev.to)}): mention `, B(signed(dv)),
      `, sentiment netto da ${net(pc.positive, pc.negative)} a ${net(c.positive, c.negative)}.`,
    ], rows, "Tutte le mention del periodo") : null,
    // the chart caption («Picchi: …») already gives the dates and values: here only the share and the cause
    picco: peak ? ins([
      `Il giorno di picco raccoglie da solo ${pctArticle(pct(peak.rows.length, n))}`, B(pct(peak.rows.length, n)), " delle mention del periodo",
      why(peak.day) ? ` (${why(peak.day)})` : "", ".",
    ], peak.rows, `Mention del ${formatDay(peak.day)}`) : null,
  });
}

/** Opening line of the Sintesi: who wins, positive or negative, and by how much (percentages on all the mentions). */
function opening(c: Ctx["c"], n: number, P: LensRow[], G: LensRow[]): Insight | null {
  const { positive: p, negative: g } = c;
  if (!p && !g) return null;
  const pp = pct(p, n);
  const gp = pct(g, n);
  const ratio = p ? (g / p).toFixed(1).replace(".", ",") : "";
  const head: InsightPart[] =
    g >= 2 * p && p > 0 ? ["Le negative superano le positive di circa ", B(`${ratio} a 1`), ` (${gp} contro ${pp}).`]
    : g > p ? [`Le negative superano le positive (${gp} contro ${pp}).`]
    : p > g ? [`Le positive superano le negative (${pp} contro ${gp}).`]
    : [`Positive e negative sono in equilibrio (${pp} e ${gp}).`];
  return ins(head, [...P, ...G], "Mention positive e negative");
}

/* Positivo: tiles show count/%/reach/interactions, bars themes/products/channels, the table the top posts.
 * Kept: the most liked product with its net sentiment on all its mentions, a theme that holds most positives.
 * Dropped: the totals sentence (tiles), «Temi principali» and «Dove si esprime» (bars), the top post (first table row). */
function positivo(x: Ctx): Insight[] {
  const P = x.rows.filter((r) => r.s === "positive");
  if (!P.length) return [ins(["Nessuna mention positiva nel periodo selezionato."])];
  return pick(PRIORITY.positivo, {
    prodotto: productBalance(x, P, "più apprezzato", "positiva", "positive"),
    concentrazione: concentration(P, "positive", x.f),
  });
}

/* Neutro: tiles show count/%/reach and the questions; bars the channels. Kept: what the questions are about
 * (not shown anywhere on the page). Dropped: count + channels (tiles, bars), the number of questions (tile). */
function neutro(x: Ctx): Insight[] {
  const N = x.rows.filter((r) => r.s === "neutral");
  if (!N.length) return [ins(["Nessuna mention neutra nel periodo selezionato."])];
  // same source as the «Domande / richieste info» tile: the sentence and the tile show the same total
  const Q = neutralQuestions(x.rows);
  const top = dominant(Q, "pr", x.f.brand) ?? dominant(Q, "t", x.f.theme);
  return pick(PRIORITY.neutro, {
    domande: top ? ins(["Le domande degli utenti riguardano soprattutto ", B(top[0]), ` (${fmt(top[1].length)} su ${fmt(Q.length)}).`], top[1], `Domande · ${top[0]}`) : null,
  });
}

/* Negativo: tiles show count/% (with delta) and «Negative da media»; bars themes/products/channels; the chart per day.
 * Kept: the share of the peak day (date and value are in the chart caption), what the media negatives are about (social vs media), a theme that holds most
 * negatives, the most criticised product with its net sentiment. Dropped: the count + previous + channel sentence
 * (tiles and bars), «Temi principali» and «Prodotti coinvolti» as lists. */
function negativo(x: Ctx): Insight[] {
  const { rows } = x;
  const G = rows.filter((r) => r.s === "negative");
  if (!G.length) return [ins(["Nessuna mention negativa nel periodo selezionato."])];
  const gm = G.filter((r) => r.media);
  const gmt = dominant(gm, "t", x.f.theme);
  const peak = peakShare(x, G, ["negative"]);
  return pick(PRIORITY.negativo, {
    // the chart caption («Picchi: …») gives date and value: only the share is new
    picco: peak ? ins([
      pctArticle(pct(peak.rows.length, G.length), true), B(pct(peak.rows.length, G.length)), " delle negative cade in un solo giorno.",
    ], peak.rows, `Negative del ${formatDay(peak.day)}`) : null,
    media: gmt ? ins([
      "Le negative dai media (news, blog, forum) parlano soprattutto di ", B(gmt[0]), ` (${fmt(gmt[1].length)} su ${fmt(gm.length)}).`,
    ], gmt[1], `Negative da media · ${gmt[0]}`) : null,
    concentrazione: concentration(G, "negative", x.f),
    prodotto: productBalance(x, G, "con più negative", "negativa", "negative"),
  });
}

/* Conversazioni · Post rilevanti: the table lists the contents by reach. Kept: how much of the reach the first one holds. */
function rilevanti(x: Ctx): Insight[] {
  const big = x.rows.slice().sort((a, b) => b.r - a.r)[0];
  const total = x.rows.reduce((t, r) => t + (r.r || 0), 0);
  return pick(PRIORITY.rilevanti, {
    reach: big && big.r > 0 ? ins([
      `Il contenuto con più reach (${who(big.a)} su ${big.p}, ${fmt(big.r)}) vale da solo ${pctArticle(pct(big.r, total))}`, B(pct(big.r, total)), " della reach del periodo.",
    ], [big], "Contenuto con più reach") : null,
  });
}

/* Conversazioni · Risposte: the table lists the threads. Kept: how much of the replies the largest thread holds and
 * its balance. Dropped: the first three threads with their text (table rows). */
function risposte(x: Ctx): Insight[] {
  // the first row of the «Post che generano più conversazione» table, also when its parent post is not in the dataset
  const t = threads(x.rows, x.parents, 1, x.owners)[0];
  const replies = x.rows.filter((r) => r.reply && r.tu).length;
  // same owner as the table row (parent post, else the replies' owner)
  const author = who(t?.owner ?? "");
  return pick(PRIORITY.risposte, {
    conversazione: t ? ins([
      `La conversazione più ampia è sotto il post di ${author}: `, B(countWord(t.rows.length, "commento", "commenti")),
      `, ${pctArticle(pct(t.rows.length, replies))}${pct(t.rows.length, replies)} delle risposte del periodo (${countWord(t.counts.negative, "negativo", "negativi")}, ${countWord(t.counts.positive, "positivo", "positivi")}).`,
    ], t.rows, `Commenti al post di ${author}`) : null,
  });
}

/* Conversazioni · Media: the table lists the articles. Kept: media against social on net sentiment.
 * Dropped: the count and the themes list (table). */
function media(x: Ctx): Insight[] {
  const M = x.rows.filter((r) => r.media);
  const S = x.rows.filter((r) => !r.media);
  const mc = sc(M);
  const scs = sc(S);
  return pick(PRIORITY.media, {
    media: M.length >= MIN_BASE && mc.positive + mc.negative > 0 ? ins([
      "Le mention dai media hanno sentiment netto ", B(net(mc.positive, mc.negative)),
      S.length && scs.positive + scs.negative > 0 ? `, contro ${net(scs.positive, scs.negative)} dei social.` : ".",
    ], M, "Copertura media") : null,
  });
}

/* Conversazioni · Promoter e detractor: the tables list the authors. Kept: how much of the positives the top promoters
 * write, how many detractors come back with more than one critique. Dropped: the promoters' names list (table). */
function community(x: Ctx): Insight[] {
  const { rows } = x;
  const P = rows.filter((r) => r.s === "positive");
  const pr = people(rows, "positive").slice(0, 3);
  const pn = pr.reduce((t, p) => t + p.mentions, 0);
  const de = ranked(rows.filter((r) => r.s === "negative" && r.a), "a");
  const again = de.filter((d) => d[1].length > 1);
  return pick(PRIORITY.community, {
    promoter: pr.length ? ins([
      pr.length === 1 ? "Il promoter più attivo (" : `I ${pr.length} promoter più attivi (`, B(names(pr.map((p) => `@${p.author}`))),
      `) ${pr.length === 1 ? "firma" : "firmano"} ${pctArticle(pct(pn, P.length))}`, B(pct(pn, P.length)), " delle mention positive.",
    ], pr.flatMap((p) => p.rows), "Mention dei promoter") : null,
    detractor: de.length ? ins([
      "Detractor: ", B(`${fmt(de.length)} ${de.length === 1 ? "autore" : "autori"}`), `, ${fmt(again.length)} con più di una critica.`,
    ], de.flatMap((d) => d[1]), "Mention dei detractor") : null,
  });
}

/* Temi e brand · Nel tempo e brand: the table lists every month (mention, sentiment, negatives, reach).
 * Kept: the comparison with the previous window, the most critical month against the others, the note when there is
 * no previous window. Dropped: one sentence per month (the monthly table). */
function trend(x: Ctx): Insight[] {
  const { rows, prev, nd, c } = x;
  const pc = prev.has ? sc(prev.rows) : null;
  const dv = dvOf(x);
  const months = byMonth(rows);
  const keys = monthsOf(rows);
  // only months with at least MONTH_MIN mentions are compared, among themselves
  const valid = keys
    .map((m) => ({ m, rs: months.get(m) ?? [] }))
    .filter((e) => e.rs.length >= MONTH_MIN)
    .map((e) => ({ ...e, neg: sc(e.rs).negative / e.rs.length }));
  const worst = valid.length >= 2 ? [...valid].sort((a, b) => b.neg - a.neg)[0] : undefined;
  const others = worst ? valid.filter((e) => e.m !== worst.m).flatMap((e) => e.rs) : [];
  const negOthers = others.length ? sc(others).negative / others.length : 1;
  // no sentence when the comparison does not hold (the others are as critical or more)
  const critical = worst && worst.neg > negOthers ? worst : undefined;
  return pick(PRIORITY.trend, {
    confronto: prev.has && prev.rows.length ? ins([
      `Confronto con ${before(nd)} (${formatRangeIt(prev.from, prev.to)}): mention `,
      B(dv === null ? "n.d." : signed(dv)),
      `, sentiment netto da ${pc ? net(pc.positive, pc.negative) : "–"} a ${net(c.positive, c.negative)}, negative da ${pc ? fmt(pc.negative) : "–"} a ${fmt(c.negative)}.`,
    ], prev.rows, "Mention del periodo precedente") : null,
    mese: critical ? ins([
      `Tra i mesi con almeno ${MONTH_MIN} mention, il più critico è `, B(formatMonthIt(critical.m)),
      `: ${pct(sc(critical.rs).negative, critical.rs.length)} di negative, contro ${pct(sc(others).negative, others.length)} negli altri.`,
    ], critical.rs.filter((r) => r.s === "negative"), `Negative di ${formatMonthIt(critical.m)}`) : null,
    "senza-precedente": prev.has && prev.rows.length ? null : ins(["Non ci sono dati per il periodo precedente: il confronto sarà disponibile con i prossimi mesi."]),
  });
}

import { formatDay, formatDayShort, formatMonthIt, formatRangeIt } from "../dateIt";
import type { LensParent, LensRow } from "./types";
import type { Days, LensFilters, PrevWindow } from "./filters";
import { spanDays } from "./filters";
import { net, pct, ranked, sc, sumReach, sumInteractions } from "./core";
import { formatInt } from "../formatNumber";
import { monthsOf, byMonth, people, threads } from "./series";

// Automatic "Insight" sentences per section (VeraLab autoInsights), recomputed on every filter change.

export type InsightPart = string | { b: string };
export interface Insight {
  /** text parts; { b } is bold */
  parts: InsightPart[];
  /** rows behind the sentence: the UI shows "vedi mention →" which opens the drawer with them */
  rows?: LensRow[];
  /** drawer title for those rows */
  title?: string;
}
export type InsightSection = "sintesi" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "impatto";

const SECTIONS: InsightSection[] = ["sintesi", "positivo", "neutro", "negativo", "conversazioni", "community", "trend", "impatto"];
const B = (t: string): InsightPart => ({ b: t });
const fmt = formatInt;
const NO_ROWS = "Nessuna mention con i filtri selezionati.";
const IMPATTO = "Dati di web analytics non disponibili: collega GA4 o Adobe, oppure importa l'export delle sessioni del sito, per vedere il confronto tra social e traffico.";
const OTHER = ["altro", "Altro"];

type Pairs = [string, LensRow[]][];
const topList = (pairs: Pairs, max = 3) => pairs.slice(0, max).map(([k, rs]) => `${k} (${fmt(rs.length)})`).join(", ");
const ins = (parts: InsightPart[], rows?: LensRow[], title?: string): Insight => ({ parts, rows, title });
const compact = (l: (Insight | null)[]): Insight[] => l.filter((x): x is Insight => x !== null);
const byImpact = (rs: LensRow[]) => rs.slice().sort((a, b) => b.i - a.i || b.r - a.r);
const signed = (v: number) => `${v > 0 ? "+" : ""}${v}%`;
const who = (a: string) => (a ? `@${a}` : "autore n.d.");

export function autoInsights(
  rows: LensRow[], prev: PrevWindow, f: LensFilters, days: Days, parents: Record<string, LensParent>,
): Record<InsightSection, Insight[]> {
  const O = {} as Record<InsightSection, Insight[]>;
  if (!rows.length) {
    for (const k of SECTIONS) O[k] = [ins([NO_ROWS])];
    return O;
  }
  const from = f.from || days?.first || rows.reduce((m, r) => (r.d < m ? r.d : m), rows[0].d);
  const to = f.to || days?.last || rows.reduce((m, r) => (r.d > m ? r.d : m), rows[0].d);
  const ctx: Ctx = { rows, prev, parents, nd: Math.max(1, spanDays(from, to)), n: rows.length, c: sc(rows) };
  O.sintesi = sintesi(ctx);
  O.positivo = positivo(ctx);
  O.neutro = neutro(ctx);
  O.negativo = negativo(ctx);
  O.conversazioni = conversazioni(ctx);
  O.community = community(ctx);
  O.trend = trend(ctx);
  O.impatto = [ins([IMPATTO])];
  return O;
}

interface Ctx {
  rows: LensRow[]; prev: PrevWindow; parents: Record<string, LensParent>;
  nd: number; n: number; c: ReturnType<typeof sc>;
}

function dvOf(x: Ctx): number | null {
  return x.prev.has && x.prev.rows.length ? Math.round((100 * (x.n - x.prev.rows.length)) / x.prev.rows.length) : null;
}

function sintesi(x: Ctx): Insight[] {
  const { rows, prev, nd, n, c } = x;
  const dv = dvOf(x);
  const pc = prev.has ? sc(prev.rows) : null;
  const G = rows.filter((r) => r.s === "negative");
  const reach = fmt(sumReach(rows));
  const peaks = ranked(rows, "d").slice(0, 3);
  const why = (d: string): string => {
    const rs = rows.filter((r) => r.d === d);
    const t1 = threads(rs, x.parents).find((t) => t.parent);
    if (t1 && t1.rows.length >= 10 && t1.parent) return `post di ${who(t1.parent.a)}: "${t1.parent.x.slice(0, 70)}…"`;
    const p1 = ranked(rs, "pr")[0];
    return p1 ? `soprattutto ${p1[0]}` : "";
  };
  const topics = ranked(rows, "t", OTHER);
  const prods = ranked(rows, "pr");
  const gt = ranked(G, "t")[0];
  const gp = ranked(G, "pr")[0];
  const P = rows.filter((r) => r.s === "positive");
  return compact([
    opening(c, n, P, G, topics[0]?.[0]),
    ins([
      B(`${fmt(n)} mention`),
      nd === 1 ? ` in 1 giorno, reach stimata ${reach}.` : ` in ${nd} giorni (${fmt(Math.round(n / nd))} al giorno), reach stimata ${reach}.`,
      dv !== null ? (nd === 1 ? " Rispetto al giorno precedente: " : ` Rispetto ai ${nd} giorni precedenti: `) : "",
      dv !== null ? B(signed(dv)) : "", " ",
      prev.has ? "" : "(nessun periodo precedente disponibile per il confronto)",
    ], rows, "Tutte le mention del periodo"),
    ins([
      "Sentiment netto ", B(net(c.positive, c.negative)),
      ` (${pct(c.positive, n)} positive, ${pct(c.negative, n)} negative)`,
      pc ? ` · periodo precedente ${net(pc.positive, pc.negative)}` : "", ".",
    ], G, "Mention negative del periodo"),
    peaks.length ? ins([
      "Giorni di picco: ",
      ...peaks.flatMap(([d, rs], i): InsightPart[] => [i ? "; " : "", B(`${formatDayShort(d)} (${fmt(rs.length)})`), why(d) ? ` – ${why(d)}` : ""]), ".",
    ], peaks.flatMap((p) => p[1]), "Mention nei giorni di picco") : null,
    topics.length ? ins([
      "Temi principali: ", B(topList(topics)), ".",
      ...(prods.length ? [" Prodotti più citati: ", B(topList(prods)), "."] : []),
    ], topics[0][1], `Tema · ${topics[0][0]}`) : null,
    G.length && (gt || gp) ? ins([
      "Negativo: ",
      ...(gt ? ["tema più citato ", B(`${gt[0]} (${gt[1].length})`)] : []),
      ...(gt && gp ? [" · "] : []),
      ...(gp ? ["prodotto con più negative ", B(`${gp[0]} (${gp[1].length})`)] : []), ".",
    ], G, "Mention negative") : null,
  ]);
}

/** Human opening line of the Sintesi: who wins, positive or negative, with the percentages on all the mentions. */
function opening(c: Ctx["c"], n: number, P: LensRow[], G: LensRow[], topTheme?: string): Insight | null {
  const { positive: p, negative: g } = c;
  if (!p && !g) return null;
  const pp = pct(p, n);
  const gp = pct(g, n);
  const ratio = p ? (g / p).toFixed(1).replace(".", ",") : "";
  const head: InsightPart[] =
    g >= 2 * p && p > 0 ? ["Le negative superano le positive di circa ", B(`${ratio} a 1`), ` (${gp} contro ${pp})`]
    : g > p ? [`Le negative superano le positive (${gp} contro ${pp})`]
    : p > g ? [`Le positive superano le negative (${pp} contro ${gp})`]
    : [`Positive e negative sono in equilibrio (${pp} e ${gp})`];
  return ins([...head, ...(topTheme ? [`; il tema più citato è ${topTheme}`] : [])], [...P, ...G], "Mention positive e negative");
}

function positivo(x: Ctx): Insight[] {
  const { rows, n } = x;
  const P = rows.filter((r) => r.s === "positive");
  if (!P.length) return [ins(["Nessuna mention positiva nel periodo selezionato."])];
  const pt = ranked(P, "t", OTHER);
  const pp = ranked(P, "pr");
  const pch = ranked(P, "p");
  const top = byImpact(P)[0];
  const ppRows = pp.length ? rows.filter((r) => r.pr.includes(pp[0][0])) : [];
  const ppc = sc(ppRows);
  return compact([
    ins([B(`${fmt(P.length)} positive`), ` (${pct(P.length, n)}), reach ${fmt(sumReach(P))}, interazioni ${fmt(sumInteractions(P))}.`], P, "Mention positive"),
    pt.length ? ins(["Temi principali: ", B(topList(pt, 4)), "."], pt[0][1], `Tema positivo · ${pt[0][0]}`) : null,
    pp.length ? ins(["Prodotti più apprezzati: ", B(topList(pp)), `. Per ${pp[0][0]} il sentiment netto è `, B(net(ppc.positive, ppc.negative)), "."], pp[0][1], `Positive · ${pp[0][0]}`) : null,
    pch.length ? ins(["Dove si esprime il positivo: ", B(topList(pch)), "."], pch[0][1], `Positive · ${pch[0][0]}`) : null,
    ins([`Mention positiva a maggiore impatto: ${who(top.a)} su ${top.p} (${fmt(top.i)} interazioni, reach ${fmt(top.r)}).`], [top], "Mention positiva a maggiore impatto"),
  ]);
}

function neutro(x: Ctx): Insight[] {
  const { rows, n } = x;
  const N = rows.filter((r) => r.s === "neutral");
  if (!N.length) return [ins(["Nessuna mention neutra nel periodo selezionato."])];
  const nch = ranked(N, "p");
  const Q = rows.filter((r) => r.q);
  const qp = ranked(Q, "pr");
  return compact([
    ins([B(`${fmt(N.length)} neutre`), ` (${pct(N.length, n)}). Canali principali: `, B(topList(nch, 4)), "."], N, "Mention neutre"),
    Q.length ? ins([B(`${fmt(Q.length)} domande`), " degli utenti."], Q, "Domande e richieste di informazioni") : null,
    Q.length && qp.length ? ins(["Prodotti più interrogati: ", B(topList(qp)), "."], qp[0][1], `Domande · ${qp[0][0]}`) : null,
  ]);
}

function negativo(x: Ctx): Insight[] {
  const { rows, n, prev } = x;
  const G = rows.filter((r) => r.s === "negative");
  if (!G.length) return [ins(["Nessuna mention negativa nel periodo selezionato."])];
  const pc = prev.has ? sc(prev.rows) : null;
  const gt = ranked(G, "t", OTHER);
  const gp = ranked(G, "pr");
  const gch = ranked(G, "p");
  const gm = G.filter((r) => r.media);
  const gday = ranked(G, "d");
  return compact([
    ins([
      B(`${fmt(G.length)} negative`), ` (${pct(G.length, n)})`,
      pc ? `, periodo precedente ${fmt(pc.negative)}` : "",
      gch.length ? `. Canale prevalente: ${gch[0][0]}` : "", ".",
    ], G, "Mention negative"),
    gt.length ? ins(["Temi principali: ", B(topList(gt, 4)), "."], gt[0][1], `Tema negativo · ${gt[0][0]}`) : null,
    gp.length ? ins(["Prodotti coinvolti: ", B(topList(gp)), "."], gp[0][1], `Negative · ${gp[0][0]}`) : null,
    gm.length ? ins([B(`${fmt(gm.length)} negative da media`), " (news, blog, forum)", ...(ranked(gm, "t").length ? [": temi ", B(topList(ranked(gm, "t")))] : []), "."], gm, "Negative da media") : null,
    gday.length ? ins(["Giorno con più negative: ", B(`${formatDayShort(gday[0][0])} (${gday[0][1].length})`), "."], gday[0][1], `Negative del ${formatDay(gday[0][0])}`) : null,
  ]);
}

function conversazioni(x: Ctx): Insight[] {
  const { rows } = x;
  const th = threads(rows, x.parents).filter((t) => t.parent).slice(0, 3);
  const media = rows.filter((r) => r.media);
  const big = rows.slice().sort((a, b) => b.r - a.r)[0];
  const mc = sc(media);
  return compact([
    ...th.map((t) => ins([
      `Post di ${who(t.parent!.a)}: `, B(`${fmt(t.rows.length)} commenti`),
      ` (${t.counts.positive} pos, ${t.counts.negative} neg) – "${(t.parent!.x || "post non nel dataset").slice(0, 90)}…"`,
    ], t.rows, `Commenti al post di ${who(t.parent!.a)}`)),
    big && big.r > 0 ? ins([`Contenuto con più reach: ${who(big.a)} su ${big.p} (${fmt(big.r)}).`], [big], "Contenuto con più reach") : null,
    media.length ? ins([
      B(`${fmt(media.length)} articoli e mention media`), `, sentiment netto ${net(mc.positive, mc.negative)}`,
      ...(ranked(media, "t").length ? ["; temi: ", B(topList(ranked(media, "t")))] : []), ".",
    ], media, "Copertura media") : null,
  ]);
}

function community(x: Ctx): Insight[] {
  const { rows } = x;
  const pr = people(rows, "positive");
  const de = ranked(rows.filter((r) => r.s === "negative" && r.a), "a");
  return compact([
    pr.length ? ins(["Promoter più attivi: ", B(pr.slice(0, 4).map((p) => `${p.author} (${p.mentions})`).join(", ")), "."], pr.flatMap((p) => p.rows), "Mention dei promoter") : null,
    ins([
      "Detractor: ", de.length ? B(`${de.length} autori`) : "nessuno",
      de.length ? `, ${de.filter((d) => d[1].length > 1).length} con più di una critica` : "", ".",
    ], de.flatMap((d) => d[1]), "Mention dei detractor"),
  ]);
}

function trend(x: Ctx): Insight[] {
  const { rows, prev, nd, c } = x;
  const pc = prev.has ? sc(prev.rows) : null;
  const dv = dvOf(x);
  const head = prev.has
    ? ins([
      `Confronto con ${nd === 1 ? "il giorno precedente" : `i ${nd} giorni precedenti`} (${formatRangeIt(prev.from, prev.to)}): mention `,
      B(dv === null ? "n.d." : signed(dv)),
      `, sentiment netto da ${pc ? net(pc.positive, pc.negative) : "–"} a ${net(c.positive, c.negative)}, negative da ${pc ? fmt(pc.negative) : "–"} a ${fmt(c.negative)}.`,
    ], prev.rows, "Mention del periodo precedente")
    : ins(["Non ci sono dati per il periodo precedente: il confronto sarà disponibile con i prossimi mesi."]);
  const months = byMonth(rows);
  return [
    head,
    ...monthsOf(rows).map((m) => {
      const rs = months.get(m) ?? [];
      const cc = sc(rs);
      return ins([B(formatMonthIt(m)), `: ${fmt(rs.length)} mention, sentiment netto ${net(cc.positive, cc.negative)}, ${fmt(cc.negative)} negative.`], rs, `Mention di ${formatMonthIt(m)}`);
    }),
  ];
}

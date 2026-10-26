import { formatInt } from "@/lib/formatNumber";
import { netN, net, pct, sc, sumInteractions, sumReach } from "@/lib/lens/core";
import type { PrevWindow } from "@/lib/lens/filters";
import { neutralQuestions } from "@/lib/lens/series";
import type { LensRow, Sentiment } from "@/lib/lens/types";
import { SENT_COLOR } from "../colors";
import { deltaBadge, neutralTone } from "../delta";
import type { KpiItem } from "../KpiGrid";

const ofSent = (rows: LensRow[], s: Sentiment) => rows.filter((r) => r.s === s);

/** Sintesi: 4 tiles (Mention, Sentiment netto, Reach, Interazioni); the sentiment split is the balance bar. Deltas only when the previous window has data. */
export function sintesiKpis(rows: LensRow[], prev: PrevWindow): KpiItem[] {
  const c = sc(rows);
  const has = prev.has;
  const pc = sc(prev.rows);
  const pos = ofSent(rows, "positive");
  const neg = ofSent(rows, "negative");
  const reach = sumReach(rows);
  const inter = sumInteractions(rows);
  return [
    { label: "Mention", value: formatInt(rows.length), count: rows.length, rows, delta: has ? deltaBadge(rows.length, prev.rows.length, "n") : null },
    { label: "Sentiment netto", value: net(c.positive, c.negative), sub: "(positive − negative) / (positive + negative)",
      title: "Sentiment netto (positive e negative)", rows: [...pos, ...neg],
      delta: has ? deltaBadge(netN(c.positive, c.negative), netN(pc.positive, pc.negative), "%") : null },
    { label: "Reach", value: formatInt(reach), count: reach, rows: rows.filter((r) => r.r > 0), delta: has ? deltaBadge(reach, sumReach(prev.rows), "n") : null },
    { label: "Interazioni", value: formatInt(inter), count: inter, rows: rows.filter((r) => r.i > 0), delta: has ? deltaBadge(inter, sumInteractions(prev.rows), "n") : null },
  ];
}

const NO_PREV: PrevWindow = { rows: [], from: "", to: "", has: false };
/** count delta vs the previous window, only when it has data (as in the Sintesi tiles); inverted = fewer is better */
const vsPrev = (prev: PrevWindow, cur: number, before: number, inverted = false) => (prev.has ? deltaBadge(cur, before, "n", inverted) : null);

/** Positivo / Neutro: mention of that sentiment (with % of all), its reach and interactions, each with the delta vs the previous window.
 *  Positivo: more is good; Neutro: a change is neither good nor bad (grey). */
export function sentimentKpis(rows: LensRow[], s: "positive" | "neutral", prev: PrevWindow = NO_PREV): KpiItem[] {
  const sub = ofSent(rows, s);
  const before = ofSent(prev.rows, s);
  const tone = s === "neutral" ? neutralTone : (d: ReturnType<typeof vsPrev>) => d;
  const label = s === "positive" ? "Mention positive" : "Mention neutre";
  const kpis: KpiItem[] = [
    { label, value: formatInt(sub.length), count: sub.length, sub: `${pct(sub.length, rows.length)} del totale`, color: SENT_COLOR[s], rows: sub,
      delta: tone(vsPrev(prev, sub.length, before.length)) },
    { label: s === "positive" ? "Reach del positivo" : "Reach del neutro", value: formatInt(sumReach(sub)), count: sumReach(sub), rows: sub.filter((r) => r.r > 0),
      delta: tone(vsPrev(prev, sumReach(sub), sumReach(before))) },
  ];
  if (s === "positive") kpis.push({ label: "Interazioni del positivo", value: formatInt(sumInteractions(sub)), count: sumInteractions(sub), rows: sub.filter((r) => r.i > 0),
    delta: vsPrev(prev, sumInteractions(sub), sumInteractions(before)) });
  return kpis;
}

/** Negativo: negative mentions (with %) and the ones from media channels (news, blogs); fewer than before is good. */
export function negativoKpis(rows: LensRow[], prev: PrevWindow = NO_PREV): KpiItem[] {
  const neg = ofSent(rows, "negative");
  const media = neg.filter((r) => r.media);
  const before = ofSent(prev.rows, "negative");
  return [
    { label: "Mention negative", value: formatInt(neg.length), count: neg.length, sub: `${pct(neg.length, rows.length)} del totale`, color: SENT_COLOR.negative, rows: neg,
      delta: vsPrev(prev, neg.length, before.length, true) },
    { label: "Negative da media (news, blog)", value: formatInt(media.length), count: media.length, sub: `${pct(media.length, neg.length)} delle negative`, color: SENT_COLOR.negative, rows: media,
      delta: vsPrev(prev, media.length, before.filter((r) => r.media).length, true) },
  ];
}

// neutral mentions flagged as questions: one source for the tile, the «Domande degli utenti» table and the Neutro Insight
export { neutralQuestions };

/** Sentiment page: the tiles of the chosen tab (Negativo keeps «Negative da media», Neutro adds the questions tile when there are questions). */
export function sentimentTabKpis(rows: LensRow[], s: Sentiment, prev: PrevWindow = NO_PREV): KpiItem[] {
  if (s === "negative") return negativoKpis(rows, prev);
  const k = sentimentKpis(rows, s, prev);
  const qs = s === "neutral" ? neutralQuestions(rows) : [];
  if (qs.length > 0) {
    k.push({ label: "Domande / richieste info", value: formatInt(qs.length), count: qs.length, sub: `${pct(qs.length, ofSent(rows, "neutral").length)} delle neutre`, rows: qs });
  }
  return k;
}

/** top n rows by interactions then reach */
export function topByImpact(rows: LensRow[], n: number): LensRow[] {
  return rows.slice().sort((a, b) => b.i - a.i || b.r - a.r).slice(0, n);
}

/** case-insensitive match on author, channel, themes, brands (rows carry no text) */
export function matchesQuery(r: LensRow, q: string): boolean {
  const t = q.trim().toLowerCase();
  if (!t) return true;
  return [r.a, r.p, ...r.t, ...r.pr].some((x) => x.toLowerCase().includes(t));
}

/** true when at least one row carries the wave-2 "question" flag */
export const hasQuestions = (rows: LensRow[]): boolean => rows.some((r) => r.q === true);

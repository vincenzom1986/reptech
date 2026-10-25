import { formatInt } from "@/lib/formatNumber";
import { netN, net, pct, sc, sumInteractions, sumReach } from "@/lib/lens/core";
import type { PrevWindow } from "@/lib/lens/filters";
import type { LensRow, Sentiment } from "@/lib/lens/types";
import { SENT_COLOR } from "../colors";
import { deltaBadge } from "../delta";
import type { KpiItem } from "../KpiGrid";

const ofSent = (rows: LensRow[], s: Sentiment) => rows.filter((r) => r.s === s);

/** Sintesi: 6 tiles (Mention, Sentiment netto, Positive, Negative, Reach, Interazioni). Deltas only when the previous window has data. */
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
    { label: "Positive", value: formatInt(c.positive), count: c.positive, sub: `${pct(c.positive, rows.length)} del totale`, color: SENT_COLOR.positive, rows: pos,
      delta: has ? deltaBadge(c.positive, pc.positive, "n") : null },
    { label: "Negative", value: formatInt(c.negative), count: c.negative, sub: `${pct(c.negative, rows.length)} del totale`, color: SENT_COLOR.negative, rows: neg,
      delta: has ? deltaBadge(c.negative, pc.negative, "n", true) : null },
    { label: "Reach", value: formatInt(reach), count: reach, rows: rows.filter((r) => r.r > 0), delta: has ? deltaBadge(reach, sumReach(prev.rows), "n") : null },
    { label: "Interazioni", value: formatInt(inter), count: inter, rows: rows.filter((r) => r.i > 0), delta: has ? deltaBadge(inter, sumInteractions(prev.rows), "n") : null },
  ];
}

/** Positivo / Neutro: mention of that sentiment (with % of all), its reach and interactions. */
export function sentimentKpis(rows: LensRow[], s: "positive" | "neutral"): KpiItem[] {
  const sub = ofSent(rows, s);
  const label = s === "positive" ? "Mention positive" : "Mention neutre";
  const kpis: KpiItem[] = [
    { label, value: formatInt(sub.length), count: sub.length, sub: `${pct(sub.length, rows.length)} del totale`, color: SENT_COLOR[s], rows: sub },
    { label: s === "positive" ? "Reach del positivo" : "Reach del neutro", value: formatInt(sumReach(sub)), count: sumReach(sub), rows: sub.filter((r) => r.r > 0) },
  ];
  if (s === "positive") kpis.push({ label: "Interazioni del positivo", value: formatInt(sumInteractions(sub)), count: sumInteractions(sub), rows: sub.filter((r) => r.i > 0) });
  return kpis;
}

/** Negativo: negative mentions (with %) and the ones from media channels (news, blogs). */
export function negativoKpis(rows: LensRow[]): KpiItem[] {
  const neg = ofSent(rows, "negative");
  const media = neg.filter((r) => r.media);
  return [
    { label: "Mention negative", value: formatInt(neg.length), count: neg.length, sub: `${pct(neg.length, rows.length)} del totale`, color: SENT_COLOR.negative, rows: neg },
    { label: "Negative da media (news, blog)", value: formatInt(media.length), count: media.length, sub: `${pct(media.length, neg.length)} delle negative`, color: SENT_COLOR.negative, rows: media },
  ];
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

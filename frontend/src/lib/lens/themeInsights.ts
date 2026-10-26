import { formatInt } from "@/lib/formatNumber";
import { pct, ranked, sc } from "./core";
import { pick, type Insight, type InsightKind } from "./insights";
import type { LensRow } from "./types";

const MIN_FOR_SHARE = 10;     // below this a "% negative" is noise
const MIN_FOR_GROWTH = 10;

/** order of the Temi sentences: what changed vs the previous window, the most critical theme, the most discussed one */
export const THEME_PRIORITY: InsightKind[] = ["confronto", "rapporto", "concentrazione"];

/** Deterministic sentences about the themes of the filtered rows (no AI): the theme that grew most against the previous
 *  window, the most critical, the most discussed (with its share). Empty when the rows carry no theme. */
export function themeInsights(rows: LensRow[], prevRows: LensRow[], hasPrev: boolean): Insight[] {
  const themes = ranked(rows, "t");
  if (!themes.length) return [];
  const total = rows.length;
  const [topName, topRows] = themes[0];
  const discussed: Insight = {
    parts: ["Il tema più discusso è ", { b: topName }, ` (${formatInt(topRows.length)} mention, ${pct(topRows.length, total)} del totale).`],
    rows: topRows, title: `Tema: ${topName}`,
  };

  const critical = themes
    .filter(([, rs]) => rs.length >= MIN_FOR_SHARE)
    .map(([name, rs]) => ({ name, rs, neg: sc(rs).negative / rs.length }))
    .filter((t) => t.neg > 0)
    .sort((a, b) => b.neg - a.neg || b.rs.length - a.rs.length)[0];
  const negRows = critical ? critical.rs.filter((r) => r.s === "negative") : [];
  const criticalIns: Insight | null = critical ? {
    parts: [{ b: critical.name }, ` è il tema più critico: ${Math.round(critical.neg * 100)}% di mention negative (${formatInt(negRows.length)} su ${formatInt(critical.rs.length)}).`],
    rows: negRows, title: `Mention negative · ${critical.name}`,
  } : null;

  let grewIns: Insight | null = null;
  if (hasPrev) {
    const was = new Map(ranked(prevRows, "t").map(([k, rs]) => [k, rs.length]));
    const grew = themes
      .map(([name, rs]) => ({ name, rs, now: rs.length, was: was.get(name) ?? 0 }))
      .filter((t) => t.now >= MIN_FOR_GROWTH && t.now > t.was)
      .sort((a, b) => b.now - b.was - (a.now - a.was))[0];
    if (grew) {
      const how = grew.was === 0 ? "è comparso nel periodo" : `è cresciuto di ${formatInt(grew.now - grew.was)} mention (da ${formatInt(grew.was)} a ${formatInt(grew.now)})`;
      grewIns = { parts: [{ b: grew.name }, ` ${how} rispetto al periodo precedente.`], rows: grew.rs, title: `Tema: ${grew.name}` };
    }
  }
  return pick(THEME_PRIORITY, { confronto: grewIns, rapporto: criticalIns, concentrazione: discussed });
}

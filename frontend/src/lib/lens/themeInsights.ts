import { formatInt } from "@/lib/formatNumber";
import { pct, ranked, sc } from "./core";
import type { Insight } from "./insights";
import type { LensRow } from "./types";

const MIN_FOR_SHARE = 10;     // below this a "% negative" is noise
const MIN_FOR_GROWTH = 10;

/** Deterministic sentences about the themes of the filtered rows (no AI): the most discussed, the most critical,
 *  the one that grew most against the previous window. Empty when the rows carry no theme. */
export function themeInsights(rows: LensRow[], prevRows: LensRow[], hasPrev: boolean): Insight[] {
  const themes = ranked(rows, "t");
  if (!themes.length) return [];
  const out: Insight[] = [];
  const total = rows.length;
  const [topName, topRows] = themes[0];
  out.push({
    parts: ["Il tema più discusso è ", { b: topName }, ` (${formatInt(topRows.length)} mention, ${pct(topRows.length, total)} del totale).`],
    rows: topRows, title: `Tema: ${topName}`,
  });

  const critical = themes
    .filter(([, rs]) => rs.length >= MIN_FOR_SHARE)
    .map(([name, rs]) => ({ name, rs, neg: sc(rs).negative / rs.length }))
    .filter((t) => t.neg > 0)
    .sort((a, b) => b.neg - a.neg || b.rs.length - a.rs.length)[0];
  if (critical) {
    const negRows = critical.rs.filter((r) => r.s === "negative");
    out.push({
      parts: [{ b: critical.name }, ` è il tema più critico: ${Math.round(critical.neg * 100)}% di mention negative (${formatInt(negRows.length)} su ${formatInt(critical.rs.length)}).`],
      rows: negRows, title: `Mention negative · ${critical.name}`,
    });
  }

  if (hasPrev) {
    const before = new Map(ranked(prevRows, "t").map(([k, rs]) => [k, rs.length]));
    const grew = themes
      .map(([name, rs]) => ({ name, rs, now: rs.length, was: before.get(name) ?? 0 }))
      .filter((t) => t.now >= MIN_FOR_GROWTH && t.now > t.was)
      .sort((a, b) => b.now - b.was - (a.now - a.was))[0];
    if (grew) {
      const how = grew.was === 0 ? "è comparso nel periodo" : `è cresciuto di ${formatInt(grew.now - grew.was)} mention (da ${formatInt(grew.was)} a ${formatInt(grew.now)})`;
      out.push({ parts: [{ b: grew.name }, ` ${how} rispetto al periodo precedente.`], rows: grew.rs, title: `Tema: ${grew.name}` });
    }
  }
  return out;
}

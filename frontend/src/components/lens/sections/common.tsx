import { formatDay } from "@/lib/dateIt";
import { safeHttpUrl } from "@/lib/safeUrl";
import { formatInt } from "@/lib/formatNumber";
import type { LensRow } from "@/lib/lens/types";
import type { Cell } from "../DataTable";
import { openLinkName } from "./convCommon";

/** "apri" link of a table row; `who` (e.g. "@mario") goes in the accessible name, so the links of the rows are distinguishable */
export const OPEN_LINK = (u: string, who = ""): Cell => {
  const href = safeHttpUrl(u);
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" aria-label={openLinkName(who)} onClick={(e) => e.stopPropagation()} className="font-semibold text-primary hover:underline">apri</a>
  ) : "–";
};

/** table head + cells shared by the "top mention" tables (rows carry no text: a row click opens the drawer) */
export const MENTION_HEAD = ["Data", "Canale", "Autore", "Temi", "Prodotto", "Interazioni", "Reach", "Link"];
export const MENTION_NUM = [5, 6];
export const mentionCells = (r: LensRow): Cell[] => [
  <span key="d" className="whitespace-nowrap">{formatDay(r.d)}</span>, r.p, r.a ? `@${r.a}` : "–", r.t.join(", ") || "–", r.pr.join(", ") || "–", formatInt(r.i), formatInt(r.r), OPEN_LINK(r.u, r.a ? `@${r.a}` : ""),
];
/** the row opens the mention; the name says channel, author and day, so rows of the same author stay distinguishable */
export const mentionDrill = (r: LensRow): [string, LensRow[]] => [`${r.p} · ${r.a ? `@${r.a} · ` : ""}${formatDay(r.d)}`, [r]];

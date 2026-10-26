import type { ReactNode } from "react";
import { LBL } from "@/lib/lens/core";
import type { LensRow } from "@/lib/lens/types";
import { safeHttpUrl } from "@/lib/safeUrl";
import { SENT_COLOR } from "../colors";

/** "apri" link for a post url (http/https only), or an en dash */
export function linkCell(u: string, label = "apri"): ReactNode {
  const href = safeHttpUrl(u);
  if (!href) return "–";
  return <a href={href} target="_blank" rel="noopener noreferrer" className="font-semibold text-primary hover:underline" onClick={(e) => e.stopPropagation()}>{label}</a>;
}

export function sentimentText(s: LensRow["s"]): ReactNode {
  if (!s) return "–";
  return <span className="inline-flex items-center gap-1.5"><i className="inline-block h-2 w-2 rounded-full" style={{ background: SENT_COLOR[s] }} />{LBL[s]}</span>;
}

export const themesText = (r: LensRow) => (r.t.length ? r.t.join(", ") : "–");
export const authorText = (a: string) => (a ? `@${a}` : "autore n.d.");

/** «Post di @veralab», or «proprietario non indicato» when the data does not say who owns the post */
export const postOwnerText = (owner: string) => (owner ? `Post di @${owner}` : "Post · proprietario non indicato");

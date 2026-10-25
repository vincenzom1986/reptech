import type { ReactNode } from "react";
import { LBL } from "@/lib/lens/core";
import type { Insight } from "@/lib/lens/insights";
import type { LensRow } from "@/lib/lens/types";
import { safeHttpUrl } from "@/lib/safeUrl";
import { SENT_COLOR } from "../colors";

/** "apri" link for a post url (http/https only), or an en dash */
export function linkCell(u: string): ReactNode {
  const href = safeHttpUrl(u);
  if (!href) return "–";
  return <a href={href} target="_blank" rel="noopener noreferrer" className="font-semibold text-primary hover:underline" onClick={(e) => e.stopPropagation()}>apri</a>;
}

export function sentimentText(s: LensRow["s"]): ReactNode {
  if (!s) return "–";
  return <span className="inline-flex items-center gap-1.5"><i className="inline-block h-2 w-2 rounded-full" style={{ background: SENT_COLOR[s] }} />{LBL[s]}</span>;
}

export const themesText = (r: LensRow) => (r.t.length ? r.t.join(", ") : "–");
export const authorText = (a: string) => (a ? `@${a}` : "autore n.d.");

/** bullets with bold parts and a "vedi mention" button, like InsightBox but without the card chrome */
export function InsightList({ insights, drill }: { insights: Insight[]; drill: (title: string, rows: LensRow[]) => void }) {
  return (
    <ul className="m-0 list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
      {insights.map((ins, i) => (
        <li key={i}>
          {ins.parts.map((p, j) => (typeof p === "string" ? <span key={j}>{p}</span> : <b key={j} className="text-foreground">{p.b}</b>))}
          {ins.rows && ins.rows.length > 0 && (
            <button type="button" className="ml-1.5 whitespace-nowrap text-[11.5px] font-bold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              onClick={() => drill(ins.title ?? "Insight", ins.rows!)}>vedi mention →</button>
          )}
        </li>
      ))}
    </ul>
  );
}

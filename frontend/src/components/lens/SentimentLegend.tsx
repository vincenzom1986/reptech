import { LBL, SENT } from "@/lib/lens/core";
import type { Sentiment } from "@/lib/lens/types";
import { SENT_COLOR } from "./colors";

/** Positivo / Neutro / Negativo legend with colored squares. */
export function SentimentLegend({ only }: { only?: Sentiment[] }) {
  return (
    <div className="mb-2.5 flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground" aria-hidden="true">
      {SENT.filter((s) => !only || only.includes(s)).map((s) => (
        <span key={s} className="inline-flex items-center gap-1.5">
          <i className="inline-block h-2.5 w-2.5 rounded-[3px]" style={{ background: SENT_COLOR[s] }} />{LBL[s]}
        </span>
      ))}
    </div>
  );
}

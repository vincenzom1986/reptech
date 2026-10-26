import { formatInt } from "@/lib/formatNumber";
import { LBL, SENT, ranked, sc } from "@/lib/lens/core";
import type { RowKey } from "@/lib/lens/core";
import type { LensRow } from "@/lib/lens/types";
import { CLICK_CLS, clickableProps, mouseClickProps } from "./clickable";
import { SENT_COLOR } from "./colors";
import { SentimentLegend } from "./SentimentLegend";

type Drill = (title: string, rows: LensRow[]) => void;

/** Usage: <StackBars rows={rows} by="p" title="Canali" drill={ctx.drill} top={15} />
 *  One stacked sentiment bar per group (ranked by count). Click the row for all its posts, a segment for that sentiment only. */
export function StackBars({ rows, by, title, drill, top = 15, skip }: {
  rows: LensRow[]; by: RowKey; title: string; drill: Drill; top?: number; skip?: string[];
}) {
  const list = ranked(rows, by, skip).slice(0, top);
  if (!list.length) return <p className="text-xs text-muted-foreground">Nessun dato con questi filtri: allarga il periodo o azzerali.</p>;
  const max = Math.max(1, ...list.map(([, rs]) => rs.length));
  return (
    <div>
      <SentimentLegend />
      {list.map(([key, rs]) => {
        const c = sc(rs);
        return (
          <div key={key} {...mouseClickProps(`${title} · ${key}: ${formatInt(rs.length)} mention`, () => drill(`${title} · ${key}`, rs))}
            className="my-1.5 flex cursor-pointer items-center gap-2.5 rounded-lg px-1 py-0.5 text-[12.5px] hover:bg-muted">
            <div {...clickableProps(`${title} · ${key}: ${formatInt(rs.length)} mention`, () => drill(`${title} · ${key}`, rs))}
              className={`${CLICK_CLS} w-32 shrink-0 truncate sm:w-48`}>{key}</div>
            <div className="flex h-3 flex-1 overflow-hidden rounded-md bg-muted" style={{ maxWidth: `${(100 * rs.length) / max}%`, minWidth: "8%" }}>
              {SENT.filter((s) => c[s]).map((s) => (
                <div key={s} {...clickableProps(`${title} · ${key} · ${LBL[s]}: ${formatInt(c[s])} mention`, () => drill(`${title} · ${key} · ${LBL[s]}`, rs.filter((r) => r.s === s)))}
                  className="h-full hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  style={{ width: `${(100 * c[s]) / rs.length}%`, background: SENT_COLOR[s] }} />
              ))}
            </div>
            <div className="w-14 text-right tabular-nums text-muted-foreground">{formatInt(rs.length)}</div>
          </div>
        );
      })}
    </div>
  );
}

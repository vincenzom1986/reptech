import { formatInt } from "@/lib/formatNumber";
import { ranked } from "@/lib/lens/core";
import type { RowKey } from "@/lib/lens/core";
import type { LensRow } from "@/lib/lens/types";
import { CLICK_CLS, clickableProps } from "./clickable";

type Drill = (title: string, rows: LensRow[]) => void;

/** Usage: <Bars rows={rows} by="dom" color="hsl(var(--primary))" title="Domini" drill={ctx.drill} top={12} />
 *  Single-color horizontal bars, one per group (ranked by count), each bar clickable. `skip` excludes group keys. */
export function Bars({ rows, by, color = "hsl(var(--primary))", title, drill, top = 12, skip }: {
  rows: LensRow[]; by: RowKey; color?: string; title: string; drill: Drill; top?: number; skip?: string[];
}) {
  const list = ranked(rows, by, skip).slice(0, top);
  if (!list.length) return <p className="text-xs text-muted-foreground">Nessun dato con questi filtri: allarga il periodo o azzerali.</p>;
  const max = Math.max(1, ...list.map(([, rs]) => rs.length));
  return (
    <div>
      {list.map(([key, rs]) => (
        <div key={key} {...clickableProps(`${title} · ${key}: ${formatInt(rs.length)} mention`, () => drill(`${title} · ${key}`, rs))}
          className={`${CLICK_CLS} my-1.5 flex items-center gap-2.5 rounded-lg px-1 py-0.5 text-[12.5px] hover:bg-muted`}>
          <div className="w-32 shrink-0 truncate sm:w-48" title={key}>{key}</div>
          <div className="h-3 flex-1 overflow-hidden rounded-md bg-muted"><div className="h-full" style={{ width: `${(100 * rs.length) / max}%`, background: color }} /></div>
          <div className="w-14 text-right tabular-nums text-muted-foreground">{formatInt(rs.length)}</div>
        </div>
      ))}
    </div>
  );
}

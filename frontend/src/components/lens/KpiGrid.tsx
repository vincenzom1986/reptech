import type { LensRow } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { ACCENT_GRADIENT } from "./colors";
import { CLICK_CLS, clickableProps } from "./clickable";
import type { DeltaBadge } from "./delta";

export interface KpiItem {
  label: string;
  value: string;
  sub?: string;
  /** CSS color or gradient for the top bar (default: the accent gradient) */
  color?: string;
  /** when given the tile is clickable and opens the drawer with these rows */
  rows?: LensRow[];
  delta?: DeltaBadge | null;
  title?: string;
}

const TONE = { up: "text-pos", down: "text-neg", flat: "text-muted-foreground" } as const;

/** Usage: <KpiGrid cols={6} items={[{ label: "Mention", value: "1.234", rows, delta: deltaBadge(cur, prev) }]} drill={ctx.drill} /> */
export function KpiGrid({ items, drill, cols = 6 }: { items: KpiItem[]; drill: (title: string, rows: LensRow[]) => void; cols?: 3 | 6 }) {
  const grid = cols === 3 ? "grid-cols-1 sm:grid-cols-3" : "grid-cols-2 md:grid-cols-3 xl:grid-cols-6";
  return (
    <div className={`mb-4 grid gap-4 ${grid}`}>
      {items.map((k, idx) => {
        const click = k.rows && k.rows.length > 0 ? clickableProps(`${k.title ?? k.label}: ${formatInt(k.rows.length)} post, apri`, () => drill(k.title ?? k.label, k.rows!)) : null;
        return (
          <div key={`${idx}-${k.label}`} {...(click ?? {})}
            className={`relative min-w-0 overflow-hidden rounded-2xl border border-border bg-card px-5 pb-4 pt-5 shadow-sm ${click ? `${CLICK_CLS} transition hover:-translate-y-0.5 hover:shadow-md` : ""}`}>
            <span aria-hidden="true" className="absolute inset-x-0 top-0 h-1" style={{ background: k.color ?? ACCENT_GRADIENT }} />
            <div className="text-[28px] font-bold tabular-nums tracking-tight">
              {k.value}
              {k.delta && <span className={`ml-1.5 text-[11.5px] font-bold ${TONE[k.delta.tone]}`}>{k.delta.text}</span>}
            </div>
            <div className="text-xs font-semibold text-muted-foreground">{k.label}</div>
            {k.sub && <div className="mt-1 text-[11.5px] text-muted-foreground">{k.sub}</div>}
          </div>
        );
      })}
    </div>
  );
}

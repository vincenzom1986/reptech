import type { LensRow } from "@/lib/lens/types";
import { formatInt } from "@/lib/formatNumber";
import { ACCENT_GRADIENT } from "./colors";
import { CLICK_CLS, clickableProps } from "./clickable";
import type { DeltaBadge } from "./delta";
import { sharedKpiFontSize } from "./kpiFont";
import { useCountUp } from "./useCountUp";

export interface KpiItem {
  label: string;
  value: string;
  /** integer to count up to on first show (counts only; never for percentages or text). `value` stays the formatted string. */
  count?: number;
  sub?: string;
  /** CSS color or gradient for the top bar (default: the accent gradient) */
  color?: string;
  /** when given the tile is clickable and opens the drawer with these rows */
  rows?: LensRow[];
  delta?: DeltaBadge | null;
  title?: string;
}

/** The big number: animated visual span (hidden from screen readers) + the final value for assistive tech. */
function KpiValue({ value, count, fontSize }: { value: string; count?: number; fontSize: string }) {
  const shown = useCountUp(count ?? 0);
  if (count === undefined) return <span className="whitespace-nowrap" style={{ fontSize }}>{value}</span>;
  return (
    <>
      <span className="sr-only">{value}</span>
      <span aria-hidden="true" className="whitespace-nowrap" style={{ fontSize }}>{formatInt(shown)}</span>
    </>
  );
}

const TONE = { up: "text-pos", down: "text-neg", flat: "text-muted-foreground" } as const;

/** Usage: <KpiGrid cols={6} items={[{ label: "Mention", value: "1.234", rows, delta: deltaBadge(cur, prev) }]} drill={ctx.drill} /> */
export function KpiGrid({ items, drill, cols = 6 }: { items: KpiItem[]; drill: (title: string, rows: LensRow[]) => void; cols?: 3 | 4 | 6 }) {
  const grid = cols === 3 ? "grid-cols-1 sm:grid-cols-3" : cols === 4 ? "grid-cols-2 xl:grid-cols-4" : "grid-cols-2 md:grid-cols-3 xl:grid-cols-6";
  const fontSize = sharedKpiFontSize(items.map((k) => k.value));
  return (
    <div className={`mb-4 grid gap-4 ${grid}`}>
      {items.map((k, idx) => {
        const click = k.rows && k.rows.length > 0 ? clickableProps(`${k.title ?? k.label}: ${formatInt(k.rows.length)} mention, apri`, () => drill(k.title ?? k.label, k.rows!)) : null;
        return (
          <div key={`${idx}-${k.label}`} {...(click ?? {})}
            className={`relative min-w-0 overflow-hidden rounded-2xl border border-border bg-card px-5 pb-4 pt-5 ${click ? `${CLICK_CLS} transition hover:border-primary/40` : ""}`}>
            <span aria-hidden="true" className="absolute inset-x-0 top-0 h-1" style={{ background: k.color ?? ACCENT_GRADIENT }} />
            <div className="font-display text-[28px] font-semibold tabular-nums tracking-tight" style={{ containerType: "inline-size" }}>
              <KpiValue value={k.value} count={k.count} fontSize={fontSize} />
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

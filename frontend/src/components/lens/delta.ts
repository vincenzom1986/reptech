import { formatInt } from "@/lib/formatNumber";

export interface DeltaBadge { text: string; tone: "up" | "down" | "flat" }

/** VeraLab delta: null when there is no previous value; "= " when unchanged; "▲ 3 pt" / "▼ 1.200".
 *  unit "%" means percentage points ("pt"); anything else is a plain count. inverted = lower is better. */
export function deltaBadge(cur: number | null | undefined, prev: number | null | undefined, unit = "%", inverted = false): DeltaBadge | null {
  if (prev === null || prev === undefined || cur === null || cur === undefined) return null;
  const d = cur - prev;
  if (!d) return { text: "= ", tone: "flat" };
  const good = inverted ? d < 0 : d > 0;
  const mag = unit === "%" ? `${Math.abs(d)} pt` : formatInt(Math.abs(d));
  return { text: `${d > 0 ? "▲ " : "▼ "}${mag}`, tone: good ? "up" : "down" };
}

/** for a quantity that is neither good nor bad when it changes (e.g. neutral mentions): same text, grey tone */
export const neutralTone = (d: DeltaBadge | null): DeltaBadge | null => (d ? { ...d, tone: "flat" } : null);

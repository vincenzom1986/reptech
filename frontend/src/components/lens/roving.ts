import { useRef, useState } from "react";
import type { KeyboardEvent } from "react";

/** Usage: nextRovingIndex(2, "ArrowDown", 10) → 3.
 *  Down/Right go to the next control, Up/Left to the previous one (no wrap: the ends stay put), Home/End to the ends;
 *  any other key → null (the browser keeps it, e.g. Tab leaves the group). */
export function nextRovingIndex(current: number, key: string, count: number): number | null {
  if (count <= 0) return null;
  if (key === "ArrowDown" || key === "ArrowRight") return Math.min(count - 1, current + 1);
  if (key === "ArrowUp" || key === "ArrowLeft") return Math.max(0, current - 1);
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}

/** text appended to the caption of a chart table whose buttons use the roving focus */
export const ROVING_HINT = "Con la tastiera: Tab entra nella tabella, le frecce passano da una riga all'altra, Invio apre le mention.";

/** Usage: const roving = useRoving(buttons.length); … <button {...roving.props(i)}>…</button>
 *  One Tab stop for a whole list of buttons (the chart tables have one per day / theme): the arrows move between them.
 *  Without it a 60-day chart costs 60 presses of Tab to get past. The button last reached keeps the Tab stop. */
export function useRoving(count: number) {
  const [active, setActive] = useState(0);
  const refs = useRef<(HTMLElement | null)[]>([]);
  const current = Math.min(active, Math.max(0, count - 1));
  return {
    props: (i: number) => ({
      tabIndex: i === current ? 0 : -1,
      ref: (el: HTMLElement | null) => { refs.current[i] = el; },
      onFocus: () => setActive(i),
      onKeyDown: (e: KeyboardEvent) => {
        const n = nextRovingIndex(i, e.key, count);
        if (n === null || n === i) { if (n === i) e.preventDefault(); return; }
        e.preventDefault();
        setActive(n);
        refs.current[n]?.focus();
      },
    }),
  };
}

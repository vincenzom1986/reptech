import { useEffect, useState } from "react";

/** the integer shown at `progress` (0..1, clamped) of a count-up towards `target` */
export function countUpValue(target: number, progress: number): number {
  return Math.round(target * Math.min(1, Math.max(0, progress)));
}

const reducedMotion = (): boolean => {
  try {
    return typeof window !== "undefined" && !!window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
};

/** Usage: const shown = useCountUp(1432);  Counts 0 → target in `durationMs` (ease-out), once, on first mount.
 *  With prefers-reduced-motion or a target ≤ 0 it returns the target at once. Later target changes are not animated. */
export function useCountUp(target: number, durationMs = 700): number {
  const instant = target <= 0 || reducedMotion();
  const [value, setValue] = useState(instant ? target : 0);
  const [played, setPlayed] = useState(instant);
  useEffect(() => {
    if (played) { setValue(target); return; }
    let raf = 0;
    const t0 = performance.now();
    const step = (now: number) => {
      const p = Math.min(1, (now - t0) / durationMs);
      setValue(countUpValue(target, 1 - Math.pow(1 - p, 3)));
      if (p < 1) raf = requestAnimationFrame(step);
      else setPlayed(true);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);
  return value;
}

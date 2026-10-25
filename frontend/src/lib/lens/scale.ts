/** Round vertical scale: smallest step in {1,2,5}x10^k giving at most 5 ticks. */
export function niceScale(max: number): { max: number; ticks: number[] } {
  if (!Number.isFinite(max) || max <= 0) return { max: 4, ticks: [1, 2, 3, 4] };
  for (let k = 0; ; k++) {
    for (const m of [1, 2, 5]) {
      const step = m * 10 ** k;
      const n = Math.ceil(max / step);
      if (n <= 5) return { max: n * step, ticks: Array.from({ length: n }, (_, i) => (i + 1) * step) };
    }
  }
}

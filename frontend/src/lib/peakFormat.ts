export function pctLabel(pct: number): string {
  return `${pct >= 0 ? "↑" : "↓"}${Math.abs(pct)}%`;
}

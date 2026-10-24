export function pctLabel(pct: number): string {
  return `${pct >= 0 ? "↑" : "↓"}${Math.abs(pct)}%`;
}

export type ExtremeLabelPosition = "top" | "bottom" | "left" | "right";

/** Dove mettere il nome di un massimo/minimo: ai bordi del grafico di lato, mai sopra i numeri degli assi. */
export function extremeLabelPosition(index: number, lastIndex: number, base: "top" | "bottom"): ExtremeLabelPosition {
  if (index === 0) return "right";
  if (index === lastIndex) return "left";
  return base;
}

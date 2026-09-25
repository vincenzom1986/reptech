/** Accessibilità (RNF-ACC-OBB-001/002): tabella dei dati equivalente a un grafico, per gli screen reader. */
export interface A11ySeries { key: string; name: string }

export function formatCell(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") return Number.isFinite(v) ? v.toLocaleString("it-IT", { maximumFractionDigits: 2 }) : "—";
  return String(v);
}

/** Righe (etichetta + un valore per serie) nell'ordine dei dati del grafico. */
export function chartRows(data: Record<string, unknown>[], x: string, series: A11ySeries[]): string[][] {
  return data.map((d) => [formatCell(d[x]), ...series.map((s) => formatCell(d[s.key]))]);
}

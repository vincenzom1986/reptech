export function formatDelta(kind: "count" | "share", delta: number | null): string {
  if (delta === null) return "—";
  const sign = delta > 0 ? "+" : "";
  const n = delta.toLocaleString("it-IT");
  return kind === "share" ? `${sign}${n} pp` : `${sign}${n}%`;
}

export function deltaTone(key: string, delta: number | null): "pos" | "neg" | "neutral" {
  if (delta === null || delta === 0) return "neutral";
  const upIsGood = key !== "negative_pct";
  return delta > 0 === upIsGood ? "pos" : "neg";
}

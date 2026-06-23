export function confidenceTone(c: number): { label: string; tone: "high" | "mid" | "low" } {
  if (c >= 0.8) return { label: "alta", tone: "high" };
  if (c >= 0.5) return { label: "media", tone: "mid" };
  return { label: "bassa", tone: "low" };
}

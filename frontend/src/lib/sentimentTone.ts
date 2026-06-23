export function sentimentTone(v: number | null): { label: string; tone: "pos" | "neu" | "neg" | "na" } {
  if (v === null || v === undefined) return { label: "n/d", tone: "na" };
  if (v > 0.33) return { label: "Positivo", tone: "pos" };
  if (v < -0.33) return { label: "Negativo", tone: "neg" };
  return { label: "Neutro", tone: "neu" };
}

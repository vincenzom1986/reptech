export function deltaLabel(d: number | null): { text: string; tone: "up" | "down" | "flat" } | null {
  if (d === null || d === undefined) return null;
  if (d > 0) return { text: `↑ +${d}`, tone: "up" };
  if (d < 0) return { text: `↓ ${d}`, tone: "down" };
  return { text: "=", tone: "flat" };
}

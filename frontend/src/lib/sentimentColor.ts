export function sentimentColor(score: number | null): string {
  if (score == null) return "hsl(var(--muted-foreground))";
  if (score > 0.15) return "hsl(var(--pos))";
  if (score < -0.15) return "hsl(var(--neg))";
  return "hsl(var(--neu))";
}

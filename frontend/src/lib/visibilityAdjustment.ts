import { VisibilityAdjustment } from "@/api";

export function visibilityAdjustmentNote(adj: VisibilityAdjustment | undefined): string | null {
  if (!adj?.reach_weight_redistributed) return null;
  const pct = adj.reach_coverage * 100;
  if (pct === 0) return "Reach assente in tutti i post: il suo peso è stato ridistribuito sulle altre componenti.";
  const share = pct > 0 && pct < 1 ? "meno dell'1%" : `${Math.round(pct)}%`;
  return `Reach presente solo nel ${share} dei post: il suo peso è stato ridistribuito sulle altre componenti.`;
}

import type { ColumnProposal } from "@/api";

/** Adds the AI's proposals ONLY to columns still empty: what the user (or the heuristics) already chose is never overwritten. */
export function mergeAiProposals(current: Record<string, string>, proposals: ColumnProposal[]): Record<string, string> {
  const next = { ...current };
  for (const p of proposals) {
    if (p.canonical_field && !next[p.column]) next[p.column] = p.canonical_field;
  }
  return next;
}

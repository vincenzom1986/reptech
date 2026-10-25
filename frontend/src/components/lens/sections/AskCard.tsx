import { Suspense, lazy, type ReactNode } from "react";
import type { AnalyticsFilters } from "@/api";
import { AI_OFF_HINT } from "@/components/ai/AiAction";
import { aiActionState, useAiStatus, type AiActionState } from "@/lib/aiStatus";
import { LensCard } from "../LensCard";

const AskPanel = lazy(() => import("@/components/ask/AskPanel").then((m) => ({ default: m.AskPanel })));

/** Pure view: no card for members or while loading; admins see the hint when the AI is off; the panel when it is on. */
export function AskCardView({ state, children }: { state: AiActionState; children: ReactNode }) {
  if (state === "hidden" || state === "loading") return null;
  return (
    <LensCard title="Chiedi ai dati">
      {state === "hint" ? <p className="text-xs text-muted-foreground">{AI_OFF_HINT}</p> : children}
    </LensCard>
  );
}

/** «Chiedi ai dati» inside Report completo: same filters as the workspace; every question goes through AskPanel's cost estimate. */
export function AskCard({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const { status } = useAiStatus();
  return (
    <AskCardView state={aiActionState(status)}>
      <Suspense fallback={null}><AskPanel projectId={projectId} filters={filters} /></Suspense>
    </AskCardView>
  );
}

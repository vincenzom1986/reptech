import { useCallback, useEffect, useMemo, useState } from "react";
import { getAnalyticsAudience } from "@/api";
import type { AnalyticsAudience, AnalyticsFilters } from "@/api";
import { AgeCoveragePanel } from "@/components/dashboard/AgeCoveragePanel";
import { GenderCoveragePanel } from "@/components/dashboard/GenderCoveragePanel";
import { Button } from "@/components/ui/button";
import { formatInt } from "@/lib/formatNumber";
import { audienceFiltersFromLens, ignoredFiltersNote } from "@/lib/lens/audienceFilters";
import type { Days, LensFilters } from "@/lib/lens/filters";
import { LensCard } from "../LensCard";

export const WHO_TITLE = "Chi parla";
export const WHO_GROUP_NOTE = "Stima di gruppo, non un dato certo sul singolo: l'età si stima da canale e linguaggio, il genere è quello dichiarato nei dati. Le fonti web e news non sono persone e restano fuori dal calcolo.";

export type WhoState =
  | { status: "loading" }
  | { status: "error" }
  | { status: "ready"; data: Pick<AnalyticsAudience, "age_breakdown" | "gender_breakdown"> };

/** the note under the card: group estimate + AI count + filters the endpoint cannot apply */
export function whoNote(state: WhoState, ignored: string[]): string {
  const parts = [WHO_GROUP_NOTE];
  if (state.status === "ready" && state.data.age_breakdown.llm_count > 0) {
    parts.push(`${formatInt(state.data.age_breakdown.llm_count)} mention hanno l'età stimata con AI.`);
  }
  const ign = ignoredFiltersNote(ignored);
  if (ign) parts.push(ign);
  return parts.join(" ");
}

/** text of the live region of «Chi parla»: visible while loading, read aloud (hidden) when the data is ready */
export function whoStatusText(state: WhoState): string {
  if (state.status === "loading") return "Carico età e genere degli autori…";
  return state.status === "ready" ? "Età e genere degli autori aggiornati." : "";
}

/** presentational: rendered by WhoSpeaksCard, and by the tests with a fixed state */
export function WhoSpeaksView({ state, ignored, onRetry }: { state: WhoState; ignored: string[]; onRetry?: () => void }) {
  return (
    <LensCard title={WHO_TITLE} note={whoNote(state, ignored)}>
      {/* always in the page: a live region announces only text that changes inside it, so it must exist before the data arrives */}
      <p role="status" className={state.status === "loading" ? "text-sm text-muted-foreground" : "sr-only"}>{whoStatusText(state)}</p>
      {state.status === "error" && (
        <div role="alert" className="space-y-2 text-sm">
          <p className="text-neg">Età e genere degli autori non disponibili in questo momento.</p>
          {onRetry && <Button type="button" size="sm" variant="outline" onClick={onRetry}>Riprova</Button>}
        </div>
      )}
      {state.status === "ready" && (
        <div className="grid gap-6 md:grid-cols-2">
          <AgeCoveragePanel data={state.data.age_breakdown} variant="lens" />
          <GenderCoveragePanel data={state.data.gender_breakdown} variant="lens" />
        </div>
      )}
    </LensCard>
  );
}

/** "Chi parla": age and gender of the authors, loaded on its own (cheap, cached on the server) with the workspace filters it supports */
export function WhoSpeaksCard({ projectId, filters, days }: { projectId: number; filters: LensFilters; days: Days }) {
  const { filters: af, ignored } = audienceFiltersFromLens(filters, days);
  // a stable key: the lens filters object changes identity on every render of the workspace
  const key = JSON.stringify(af);
  const query = useMemo(() => JSON.parse(key) as AnalyticsFilters, [key]);
  const [state, setState] = useState<WhoState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setState({ status: "loading" });
    getAnalyticsAudience(projectId, query)
      .then((d) => { if (!cancelled) setState({ status: "ready", data: d }); })
      .catch(() => { if (!cancelled) setState({ status: "error" }); });
    return () => { cancelled = true; };
  }, [projectId, query, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return <WhoSpeaksView state={state} ignored={ignored} onRetry={retry} />;
}

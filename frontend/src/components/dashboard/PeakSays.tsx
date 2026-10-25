import { useState } from "react";
import { AiAction } from "@/components/ai/AiAction";
import { filterParams } from "@/lib/aiEstimate";
import { aiErrorText } from "@/lib/aiStatus";
import { AnalyticsFilters, PeakSummary, fetchPeakSummary } from "@/api";

export function PeakSays({ projectId, weekStart, filters, polarity }: {
  projectId: number; weekStart: string; filters: AnalyticsFilters; polarity?: "positive" | "negative";
}) {
  const [state, setState] = useState<{ loading: boolean; text?: string; error?: string }>({ loading: false });
  // The peak card around this button is itself clickable (it filters the period): a click here must stay here.
  function load() {
    if (state.loading || state.text || state.error) return; // cache: non richiamare
    setState({ loading: true });
    fetchPeakSummary(projectId, weekStart, filters, undefined, polarity)
      .then((r: PeakSummary) => setState({ loading: false, text: r.summary }))
      .catch((e) => setState({ loading: false, error: aiErrorText(e, "Sintesi non disponibile") }));
  }
  if (state.text) return <div className="mt-1 text-xs text-foreground" onClick={(e) => e.stopPropagation()}>{state.text}</div>;
  if (state.error) return <div className="mt-1 text-xs text-neg">{state.error}</div>;
  return (
    <span className="mt-1 block" onClick={(e) => e.stopPropagation()}>
      <AiAction feature="peak_summary" projectId={projectId} params={{ week_start: weekStart, ...filterParams(filters), ...(polarity ? { polarity } : {}) }} variant="ghost" hint={false} onRun={load} disabled={state.loading}
        className="h-auto px-0 py-0 text-xs font-medium text-primary hover:bg-transparent hover:underline"
        label={state.loading ? "Sto leggendo…" : "Cosa si dice"} />
    </span>
  );
}

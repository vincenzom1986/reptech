import { useState } from "react";
import { AnalyticsFilters, PeakSummary, fetchPeakSummary } from "@/api";

export function PeakSays({ projectId, weekStart, filters, polarity }: {
  projectId: number; weekStart: string; filters: AnalyticsFilters; polarity?: "positive" | "negative";
}) {
  const [state, setState] = useState<{ loading: boolean; text?: string; error?: boolean }>({ loading: false });
  // The peak card around this button is itself clickable (it filters the period): a click here must stay here.
  function load(e: React.MouseEvent) {
    e.stopPropagation();
    if (state.loading || state.text || state.error) return; // cache: non richiamare
    setState({ loading: true });
    fetchPeakSummary(projectId, weekStart, filters, undefined, polarity)
      .then((r: PeakSummary) => setState({ loading: false, text: r.summary }))
      .catch(() => setState({ loading: false, error: true }));
  }
  if (state.text) return <div className="mt-1 text-xs text-foreground" onClick={(e) => e.stopPropagation()}>{state.text}</div>;
  if (state.error) return <div className="mt-1 text-xs text-neg">Sintesi non disponibile</div>;
  return (
    <button type="button" onClick={load} disabled={state.loading}
      className="mt-1 text-xs font-medium text-primary hover:underline disabled:opacity-60">
      {state.loading ? "Sto leggendo…" : "Cosa si dice"}
    </button>
  );
}

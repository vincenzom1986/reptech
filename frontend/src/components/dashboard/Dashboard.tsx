import { useEffect, useMemo, useState } from "react";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult,
  getAnalyticsSummary, getIndices,
} from "../../api";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { TrendChart } from "./TrendChart";
import { SentimentChart } from "./SentimentChart";
import { ChannelChart } from "./ChannelChart";
import { TopList } from "./TopList";
import { IndexSettings } from "./IndexSettings";

export function Dashboard({
  projectId, filters, onFilters,
}: {
  projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void;
}) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
  }, [projectId, filters, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <p className="text-gray-500">Caricamento dashboard…</p>;
  if (summary.total_mentions === 0) {
    return (
      <div>
        <Filters value={filters} channels={channels} onChange={onFilters} />
        <p className="text-gray-500">Nessun dato per i filtri selezionati.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks} />
          </>
        ) : (
          <p className="text-gray-500 md:col-span-2">Indici: dati insufficienti (serve più di un giorno di dati).</p>
        )}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <TrendChart data={summary.trend} />
        <SentimentChart summary={summary} />
        <ChannelChart data={summary.channel_breakdown} />
        <TopList title="Top autori" rows={summary.top_authors.map((a) => ({ label: a.author_handle ?? "(n/d)", value: `reach ${a.reach}` }))} />
        <TopList title="Top post" rows={summary.top_posts.map((p) => ({ label: p.text ?? "(senza testo)", value: `reach ${p.reach ?? 0}` }))} />
        <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult, WordCloudTerm,
  getAnalyticsSummary, getIndices, getWordCloud,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { SentimentChart } from "./SentimentChart";
import { SentimentOverTime } from "./SentimentOverTime";
import { VolumePeaks } from "./VolumePeaks";
import { ChannelList } from "./ChannelList";
import { TopAuthorsTable } from "./TopAuthorsTable";
import { WordCloud } from "./WordCloud";
import { IndexSettings } from "./IndexSettings";
import { ConversationTypes } from "./ConversationTypes";

function Kpi({ label, value }: { label: string; value: string }) {
  return (
    <Card><CardContent className="p-4">
      <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className="mt-1 text-2xl font-bold tracking-tight">{value}</div>
    </CardContent></Card>
  );
}

export function Dashboard({
  projectId, filters, onFilters,
}: { projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void }) {
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [cloud, setCloud] = useState<WordCloudTerm[] | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
    setCloud(null);
    getWordCloud(projectId, filters).then(setCloud).catch(() => setCloud([]));
  }, [projectId, filters, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>;
  if (summary.total_mentions === 0) {
    return (
      <div className="space-y-4">
        <Filters value={filters} channels={channels} onChange={onFilters} />
        <Card><CardContent className="grid place-items-center p-12 text-center text-sm text-muted-foreground">Nessun dato per i filtri selezionati.</CardContent></Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Mentions" value={String(summary.total_mentions)} />
        <Kpi label="Reach totale" value={summary.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Interazioni" value={summary.total_interactions.toLocaleString("it-IT")} />
        <Kpi label="Positivi" value={String(summary.sentiment_breakdown.positive)} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {indices && !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta} />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
      </div>
      <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} />
      <div className="grid gap-4 md:grid-cols-2">
        <SentimentChart summary={summary} />
        <SentimentOverTime data={summary.sentiment_over_time} />
        <ChannelList data={summary.channel_breakdown} />
        <ConversationTypes data={summary.conversation_types} />
        <TopAuthorsTable rows={summary.top_authors_enriched} />
      </div>
      <WordCloud terms={cloud ?? []} loading={cloud === null} />
      <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
    </div>
  );
}

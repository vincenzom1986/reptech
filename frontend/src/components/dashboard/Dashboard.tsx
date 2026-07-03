import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Info } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  AnalyticsFilters, AnalyticsSummary, IndicesResult, WordCloudTerm,
  getAnalyticsSummary, getIndices, getIndexConfig, getWordCloud,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { pct } from "@/lib/pct";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { SentimentChart } from "./SentimentChart";
import { SentimentOverTime } from "./SentimentOverTime";
import { VolumePeaks } from "./VolumePeaks";
import { InteractionsOverTime } from "./InteractionsOverTime";
import { ChannelList } from "./ChannelList";
import { TopAuthorsTable } from "./TopAuthorsTable";
import { WordCloud } from "./WordCloud";
import { IndexSettings } from "./IndexSettings";
import { ConversationTypes } from "./ConversationTypes";
import { TopInfluencers } from "./TopInfluencers";
import { RankedBarList } from "./RankedBarList";
import { CoveragePanel } from "./CoveragePanel";
import { WhatsChanging } from "./WhatsChanging";
import { EntityPanel } from "./EntityPanel";
import { TrackedBrands } from "./TrackedBrands";

function Kpi({ label, value, valueClass, hint, sub }: { label: string; value: string; valueClass?: string; hint?: ReactNode; sub?: string }) {
  return (
    <Card><CardContent className="p-4">
      <div className="flex items-center gap-1 text-xs uppercase tracking-wide text-muted-foreground">{label}{hint}</div>
      <div className={`mt-1 text-2xl font-bold tracking-tight ${valueClass ?? ""}`}>{value}</div>
      {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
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
  const [brandNames, setBrandNames] = useState<string[]>([]);

  useEffect(() => {
    getAnalyticsSummary(projectId, filters).then(setSummary).catch(() => setSummary(null));
    getIndices(projectId, filters).then(setIndices).catch(() => setIndices(null));
    setCloud(null);
    getWordCloud(projectId, filters).then(setCloud).catch(() => setCloud([]));
  }, [projectId, filters, reloadKey]);

  useEffect(() => {
    getIndexConfig(projectId)
      .then((c) => setBrandNames((c.tracked_brands ?? []).map((b) => b.name)))
      .catch(() => setBrandNames([]));
  }, [projectId, reloadKey]);

  const channels = useMemo(
    () => (summary?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [summary],
  );

  if (!summary) return <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>;
  if (summary.total_mentions === 0) {
    return (
      <div className="space-y-4">
        <Filters value={filters} channels={channels} brands={brandNames} onChange={onFilters} />
        <Card><CardContent className="grid place-items-center p-12 text-center text-sm text-muted-foreground">Nessun dato per i filtri selezionati.</CardContent></Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} brands={brandNames} onChange={onFilters} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi label="Mentions" value={String(summary.total_mentions)} />
        <Kpi label="Reach totale" value={summary.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Interazioni" value={summary.total_interactions.toLocaleString("it-IT")}
          hint={
            <TooltipProvider><Tooltip>
              <TooltipTrigger asChild><Info className="h-3 w-3 cursor-help opacity-60" /></TooltipTrigger>
              <TooltipContent className="max-w-xs">Somma di like + commenti + condivisioni quando presenti nei dati; altrimenti il campo «engagement» dell'export.</TooltipContent>
            </Tooltip></TooltipProvider>
          } />
        <Kpi label="Positivi" value={String(summary.sentiment_breakdown.positive)} valueClass="text-pos"
          sub={pct(summary.sentiment_breakdown.positive, summary.total_mentions)} />
        <Kpi label="Neutri" value={String(summary.sentiment_breakdown.neutral)} valueClass="text-muted-foreground"
          sub={pct(summary.sentiment_breakdown.neutral, summary.total_mentions)} />
        <Kpi label="Negativi" value={String(summary.sentiment_breakdown.negative)} valueClass="text-neg"
          sub={pct(summary.sentiment_breakdown.negative, summary.total_mentions)} />
      </div>
      <WhatsChanging projectId={projectId} filters={filters} />
      <TrackedBrands projectId={projectId} filters={filters} />
      <div className="grid gap-4 md:grid-cols-2">
        {indices === null ? (
          <>
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </>
        ) : !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="0–100 · relativo nel periodo"
              delta={indices.visibility.delta} extremes={indices.visibility.extremes} kind="visibility" />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`copertura sentiment ${(indices.reputational_impact.coverage * 100).toFixed(0)}%`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta}
              extremes={indices.reputational_impact.extremes} kind="reputational" />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
      </div>
      <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} projectId={projectId} filters={filters} />
      <InteractionsOverTime data={summary.weekly_interactions} projectId={projectId} filters={filters} />
      <div className="grid gap-4 md:grid-cols-2">
        <SentimentChart summary={summary} />
        <SentimentOverTime data={summary.sentiment_over_time} extremes={summary.sentiment_extremes} projectId={projectId} filters={filters} />
        <ChannelList data={summary.channel_breakdown} />
        <ConversationTypes data={summary.conversation_types} />
      </div>
      <TopAuthorsTable rows={summary.top_authors_enriched} />
      <TopInfluencers data={summary.top_influencers ?? []} />
      <div className="grid gap-4 md:grid-cols-2">
        <RankedBarList
          title="Domini"
          hint="I domini web più citati nelle conversazioni (dai link condivisi). Volume = numero di menzioni."
          items={(summary.domain_breakdown ?? []).map((d) => ({ label: d.domain, volume: d.volume }))}
        />
        <RankedBarList
          title="Tipo media"
          hint="Tipo di contenuto dei post. Più foto in un post = 'Foto'; post con più tipi diversi = 'Misto'. Volume = numero di post."
          items={(summary.media_type_breakdown ?? []).map((m) => ({ label: m.media_type, volume: m.volume }))}
        />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <CoveragePanel title="Geo · Paese"
          hint="Paese dichiarato degli autori (dai metadati). Barre = n° post per paese; '(sconosciuto)' escluso. Sotto il 15% di copertura il dato è considerato non rappresentativo."
          breakdown={summary.country_breakdown} />
        <CoveragePanel title="Demografia · Genere"
          hint="Genere dichiarato degli autori (dai metadati). Barre = n° post per genere; '(sconosciuto)' escluso. Sotto il 15% di copertura il dato è considerato non rappresentativo."
          breakdown={summary.gender_breakdown} />
      </div>
      <WordCloud terms={cloud ?? []} loading={cloud === null} />
      <EntityPanel projectId={projectId} filters={filters} />
      <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
    </div>
  );
}

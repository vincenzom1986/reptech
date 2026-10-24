import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Info } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  AnalyticsFilters, AnalyticsOverview, AnalyticsSummary, IndicesResult,
  getAnalyticsOverview, getAnalyticsSummary, getIndices, getIndexConfig,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { pct } from "@/lib/pct";
import { Filters } from "./Filters";
import { IndexCard } from "./IndexCard";
import { visibilityAdjustmentNote } from "@/lib/visibilityAdjustment";
import { SentimentChart } from "./SentimentChart";
import { SentimentOverTime } from "./SentimentOverTime";
import { VolumePeaks } from "./VolumePeaks";
import { InteractionsOverTime } from "./InteractionsOverTime";
import { ChannelList } from "./ChannelList";
import { WordCloud } from "./WordCloud";
import { IndexSettings } from "./IndexSettings";
import { ConversationTypes } from "./ConversationTypes";
import { WhatsChanging } from "./WhatsChanging";
import { ExecutiveSummary } from "./ExecutiveSummary";
import { EntityPanel } from "./EntityPanel";
import { TrackedBrands } from "./TrackedBrands";
import { AudienceDetails } from "./AudienceDetails";

function Kpi({ label, value, valueClass, hint, sub }: { label: string; value: string; valueClass?: string; hint?: ReactNode; sub?: string }) {
  return (
    <Card className="relative overflow-hidden pt-1">
      <div className="absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r from-[hsl(var(--primary))] to-[hsl(262,60%,75%)]" />
      <CardContent className="p-4">
        <div className="flex items-center gap-1 text-xs uppercase tracking-wide text-muted-foreground">{label}{hint}</div>
        <div className={`mt-1 text-2xl font-bold tracking-tight ${valueClass ?? ""}`}>{value}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      </CardContent>
    </Card>
  );
}

function SectionSkeleton({ className = "h-64" }: { className?: string }) {
  return <Skeleton className={`${className} rounded-xl`} />;
}

export function Dashboard({
  projectId, filters, onFilters,
}: { projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void }) {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [brandNames, setBrandNames] = useState<string[]>([]);

  useEffect(() => {
    let cancelled = false;
    setOverview(null);
    setSummary(null);
    setIndices(null);
    getAnalyticsOverview(projectId, filters)
      .then((data) => { if (!cancelled) setOverview(data); })
      .catch(() => { if (!cancelled) setOverview(null); });
    getAnalyticsSummary(projectId, filters, { lite: true })
      .then((data) => {
        if (cancelled) return;
        setSummary(data);
        // Idratazione in background: il summary completo riporta le etichette
        // tema di picchi/estremi (in lite sono null); arriva dopo il primo
        // paint senza bloccarlo.
        getAnalyticsSummary(projectId, filters)
          .then((full) => { if (!cancelled) setSummary(full); })
          .catch(() => { /* si resta sul lite: dashboard comunque completa nei numeri */ });
      })
      .catch(() => { if (!cancelled) setSummary(null); });
    getIndices(projectId, filters)
      .then((data) => { if (!cancelled) setIndices(data); })
      .catch(() => { if (!cancelled) setIndices(null); });
    return () => { cancelled = true; };
  }, [projectId, filters, reloadKey]);

  useEffect(() => {
    getIndexConfig(projectId)
      .then((c) => setBrandNames((c.tracked_brands ?? []).map((b) => b.name)))
      .catch(() => setBrandNames([]));
  }, [projectId, reloadKey]);

  const base = overview ?? summary;
  const channels = useMemo(
    () => (base?.channel_breakdown ?? []).map((c) => c.channel).filter((c): c is string => !!c),
    [base],
  );

  const stickyFilters = (
    <div className="sticky top-0 z-10 -mx-6 px-6 py-2 backdrop-blur-sm bg-background/80 border-b border-border/50">
      <Filters value={filters} channels={channels} brands={brandNames} onChange={onFilters} />
    </div>
  );

  if (!base) {
    return (
      <div className="space-y-4">
        {stickyFilters}
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}
        </div>
      </div>
    );
  }

  if (base.total_mentions === 0) {
    return (
      <div className="space-y-4">
        {stickyFilters}
        <Card><CardContent className="grid place-items-center p-12 text-center text-sm text-muted-foreground">Nessun dato per i filtri selezionati.</CardContent></Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {stickyFilters}
      <ExecutiveSummary projectId={projectId} filters={filters} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi label="Menzioni" value={String(base.total_mentions)} />
        <Kpi label="Reach totale" value={base.total_reach.toLocaleString("it-IT")} />
        <Kpi label="Interazioni" value={base.total_interactions.toLocaleString("it-IT")}
          hint={
            <TooltipProvider><Tooltip>
              <TooltipTrigger asChild><Info className="h-3 w-3 cursor-help opacity-60" /></TooltipTrigger>
              <TooltipContent className="max-w-xs">Somma di like + commenti + condivisioni quando presenti nei dati; altrimenti il campo «engagement» dell'export.</TooltipContent>
            </Tooltip></TooltipProvider>
          } />
        <Kpi label="Positivi" value={String(base.sentiment_breakdown.positive)} valueClass="text-pos"
          sub={pct(base.sentiment_breakdown.positive, base.total_mentions)} />
        <Kpi label="Neutri" value={String(base.sentiment_breakdown.neutral)} valueClass="text-muted-foreground"
          sub={pct(base.sentiment_breakdown.neutral, base.total_mentions)} />
        <Kpi label="Negativi" value={String(base.sentiment_breakdown.negative)} valueClass="text-neg"
          sub={pct(base.sentiment_breakdown.negative, base.total_mentions)} />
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
              footnotes={[visibilityAdjustmentNote(indices.visibility.adjustment)].filter((n): n is string => n !== null)}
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
      {summary ? (
        <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} projectId={projectId} filters={filters} onFilter={(patch) => onFilters({ ...filters, ...patch })} />
      ) : <SectionSkeleton className="h-80" />}
      {summary ? (
        <InteractionsOverTime data={summary.weekly_interactions} projectId={projectId} filters={filters} onFilter={(patch) => onFilters({ ...filters, ...patch })} />
      ) : <SectionSkeleton className="h-80" />}
      <div className="grid gap-4 md:grid-cols-3">
        <SentimentChart summary={base} />
        {summary ? (
          <div className="md:col-span-2">
            <SentimentOverTime data={summary.sentiment_over_time} extremes={summary.sentiment_extremes} projectId={projectId} filters={filters} onFilter={(patch) => onFilters({ ...filters, ...patch })} />
          </div>
        ) : <SectionSkeleton className="md:col-span-2" />}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <ChannelList
          data={base.channel_breakdown}
          activeChannel={filters.channel ?? null}
          onFilter={(patch) => onFilters({ ...filters, ...patch })}
        />
        {summary ? <ConversationTypes data={summary.conversation_types} /> : <SectionSkeleton />}
      </div>
      <AudienceDetails projectId={projectId} filters={filters} />
      <WordCloud projectId={projectId} filters={filters} />
      <EntityPanel projectId={projectId} filters={filters} />
      <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
    </div>
  );
}

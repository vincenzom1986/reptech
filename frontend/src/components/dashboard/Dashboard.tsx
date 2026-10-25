import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Info } from "lucide-react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  AnalyticsFilters, AnalyticsOverview, AnalyticsSummary, IndicesResult,
  getAnalyticsOverview, getAnalyticsSummary, getIndices, getIndexConfig,
} from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatInt, formatKpi, formatPct } from "@/lib/formatNumber";
import { FiltersBar } from "./Filters";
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
import { PostsDrawerProvider, usePostsDrawer } from "./PostsDrawer";
import { PostsFilter } from "@/lib/postsQuery";
import { cn } from "@/lib/utils";

function Kpi({ label, value, valueClass, hint, sub, onOpen }: {
  label: string; value: string; valueClass?: string; hint?: ReactNode; sub?: string; onOpen?: () => void;
}) {
  const interactive = onOpen
    ? {
        role: "button" as const, tabIndex: 0, onClick: onOpen,
        "aria-label": `${label}: ${value}. Vedi i post`,
        onKeyDown: (e: React.KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(); } },
      }
    : {};
  return (
    <Card {...interactive}
      className={cn("relative overflow-hidden pt-1", onOpen && "cursor-pointer transition-all hover:-translate-y-0.5 hover:shadow-[0_14px_34px_hsl(var(--primary-2)/0.14)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring")}>
      <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-[hsl(var(--primary))] to-[hsl(var(--primary-2))]" />
      <CardContent className="p-4">
        <div className="flex items-center gap-1 text-xs font-semibold text-muted-foreground">
          {label}<span onClick={(e) => e.stopPropagation()}>{hint}</span>
        </div>
        <div className={`mt-1 text-[28px] font-bold leading-tight tracking-tight tabular-nums ${valueClass ?? ""}`}>{value}</div>
        {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
        {onOpen && <div className="mt-1 text-[11px] font-medium text-primary">Vedi i post →</div>}
      </CardContent>
    </Card>
  );
}

function SectionSkeleton({ className = "h-64" }: { className?: string }) {
  return <Skeleton className={`${className} rounded-xl`} />;
}

type Extra = "audience" | "wordcloud";

interface DashboardProps { projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void }

export function Dashboard(props: DashboardProps) {
  return (
    <PostsDrawerProvider projectId={props.projectId} filters={props.filters}>
      <DashboardBody {...props} />
    </PostsDrawerProvider>
  );
}

function DashboardBody({ projectId, filters, onFilters }: DashboardProps) {
  const posts = usePostsDrawer();
  const open = (filter: PostsFilter) => (posts ? () => posts.openPosts({ filter }) : undefined);
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [indices, setIndices] = useState<IndicesResult | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [brandNames, setBrandNames] = useState<string[]>([]);
  const [extras, setExtras] = useState<Set<Extra>>(new Set());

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
    <FiltersBar projectId={projectId} value={filters} channels={channels} brands={brandNames} onChange={onFilters} />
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
        <Card><CardContent className="grid place-items-center gap-3 p-12 text-center text-sm text-muted-foreground">
          <span>Nessun dato per i filtri selezionati.</span>
          <button type="button" className="rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-muted"
            onClick={() => onFilters({ ...filters, from: undefined, to: undefined, channel: undefined, brand: undefined })}>
            Rimuovi periodo, canale e brand
          </button>
        </CardContent></Card>
      </div>
    );
  }

  const reachUnavailable = base.total_reach === 0 || indices?.visibility.adjustment?.reach_weight_redistributed === true;
  const toggleExtra = (k: Extra) => setExtras((s) => { const n = new Set(s); n.has(k) ? n.delete(k) : n.add(k); return n; });
  const chip = (k: Extra, label: string) => (
    <button key={k} type="button" aria-pressed={extras.has(k)} onClick={() => toggleExtra(k)}
      className={`rounded-full border px-3 py-1 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${extras.has(k)
        ? "border-primary bg-primary/10 font-medium text-primary" : "border-border text-muted-foreground hover:bg-muted"}`}>
      {label}
    </button>
  );

  return (
    <div className="space-y-4">
      {stickyFilters}
      <div className="grid gap-4 md:grid-cols-2">
        {indices === null ? (
          <>
            <Skeleton className="h-44 rounded-xl" />
            <Skeleton className="h-44 rounded-xl" />
          </>
        ) : !indices.insufficient_data ? (
          <>
            <IndexCard title="Indice di Visibilità" value={indices.visibility.value}
              series={indices.visibility.series} subtitle="scala 0–100 · relativo nel periodo"
              footnotes={[visibilityAdjustmentNote(indices.visibility.adjustment)].filter((n): n is string => n !== null)}
              delta={indices.visibility.delta} extremes={indices.visibility.extremes} kind="visibility" projectId={projectId} filters={filters} />
            <IndexCard title="Impatto Reputazionale" value={indices.reputational_impact.value}
              series={indices.reputational_impact.series}
              subtitle={`scala −100…+100 · copertura sentiment ${formatPct(indices.reputational_impact.coverage, 1)}`}
              footnotes={indices.reputational_impact.fallbacks}
              delta={indices.reputational_impact.delta}
              extremes={indices.reputational_impact.extremes} kind="reputational" projectId={projectId} filters={filters} />
          </>
        ) : (
          <Card className="md:col-span-2"><CardContent className="p-8 text-center text-sm text-muted-foreground">Indici: dati insufficienti (serve più di un giorno di dati).</CardContent></Card>
        )}
      </div>
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        <Kpi label="Menzioni" value={formatKpi(base.total_mentions)} sub={`${formatInt(base.total_mentions)} dopo i filtri attivi`} onOpen={open({})} />
        <Kpi label="Interazioni" value={formatKpi(base.total_interactions)} sub={formatInt(base.total_interactions)} onOpen={open({ order: "interactions" })}
          hint={
            <TooltipProvider><Tooltip>
              <TooltipTrigger asChild><Info className="h-3 w-3 cursor-help opacity-60" aria-label="Come si calcolano le interazioni" /></TooltipTrigger>
              <TooltipContent className="max-w-xs">Somma di like + commenti + condivisioni quando presenti nei dati; altrimenti il campo «engagement» dell'export.</TooltipContent>
            </Tooltip></TooltipProvider>
          } />
        {reachUnavailable ? (
          <Card className="pt-1">
            <CardContent className="p-4">
              <div className="text-xs uppercase tracking-wide text-muted-foreground">Reach</div>
              <div className="mt-1 text-sm text-muted-foreground">Non disponibile: il dato è assente negli export. Gli indici usano interazioni e follower.</div>
            </CardContent>
          </Card>
        ) : (
          <Kpi label="Reach totale" value={formatKpi(base.total_reach)} sub={formatInt(base.total_reach)} />
        )}
        <Kpi label="Positivi" value={formatInt(base.sentiment_breakdown.positive)} valueClass="text-pos"
          sub={formatPct(base.sentiment_breakdown.positive, base.total_mentions)} onOpen={open({ sentiment: "pos" })} />
        <Kpi label="Neutri" value={formatInt(base.sentiment_breakdown.neutral)} valueClass="text-muted-foreground"
          sub={formatPct(base.sentiment_breakdown.neutral, base.total_mentions)} onOpen={open({ sentiment: "neu" })} />
        <Kpi label="Negativi" value={formatInt(base.sentiment_breakdown.negative)} valueClass="text-neg"
          sub={formatPct(base.sentiment_breakdown.negative, base.total_mentions)} onOpen={open({ sentiment: "neg" })} />
      </div>
      <ExecutiveSummary projectId={projectId} filters={filters} />
      <WhatsChanging projectId={projectId} filters={filters} autoLoad />
      {brandNames.length > 0 && <TrackedBrands projectId={projectId} filters={filters} autoLoad />}
      {summary ? (
        <VolumePeaks data={summary.weekly_trend} peaks={summary.peaks} extremes={summary.weekly_extremes} projectId={projectId} filters={filters} onFilter={(patch) => onFilters({ ...filters, ...patch })} />
      ) : <SectionSkeleton className="h-80" />}
      {summary ? (
        <InteractionsOverTime data={summary.weekly_interactions} projectId={projectId} filters={filters} onFilter={(patch) => onFilters({ ...filters, ...patch })} />
      ) : <SectionSkeleton className="h-80" />}
      <div className="grid gap-4 md:grid-cols-3">
        <SentimentChart summary={base} onSelect={posts ? (sentiment) => posts.openPosts({ filter: { sentiment } }) : undefined} />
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
      <EntityPanel projectId={projectId} filters={filters} autoLoad />
      <Card>
        <CardContent className="flex flex-wrap items-center gap-2 p-4">
          <span className="text-sm font-medium">Approfondimenti</span>
          <span className="text-xs text-muted-foreground">caricati solo quando li apri</span>
          <div className="ml-auto flex flex-wrap gap-2" role="group" aria-label="Approfondimenti">
            {chip("audience", "Audience: autori, influencer, domini")}
            {chip("wordcloud", "Word cloud")}
          </div>
        </CardContent>
      </Card>
      {extras.has("audience") && <AudienceDetails projectId={projectId} filters={filters} autoLoad />}
      {extras.has("wordcloud") && <WordCloud projectId={projectId} filters={filters} autoLoad />}
      <IndexSettings projectId={projectId} onSaved={() => setReloadKey((k) => k + 1)} />
    </div>
  );
}

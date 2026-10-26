import { Suspense, lazy, useId, useMemo } from "react";
import { formatMonthIt, formatMonthShortIt } from "@/lib/dateIt";
import { toAnalyticsFilters, themeInsights, untaggedCoverage } from "@/lib/lens";
import { autoInsights } from "@/lib/lens/insights";
import { net, pct, sc, sumReach } from "@/lib/lens/core";
import { byMonth, monthsOf } from "@/lib/lens/series";
import type { LensRow } from "@/lib/lens/types";
import { TEMI_TABS } from "@/lib/nav";
import { formatInt } from "@/lib/formatNumber";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { Bars } from "../Bars";
import { DataTable } from "../DataTable";
import type { Cell } from "../DataTable";
import { InsightBox } from "../InsightBox";
import { LensCard } from "../LensCard";
import { TabPanel, Tabs } from "../Tabs";
import type { SectionCtx } from "../ctx";
import { crossTab } from "./crossTab";
import type { CrossTab } from "./crossTab";
import { brandsCardState } from "./trendBrands";
import { BrandRadarCard, BrandRadarNoThemes } from "./BrandRadarCard";
import { themePriority } from "@/lib/lens/themeMap";
import { ThemePriority } from "../ThemePriority";
import { CoThemes } from "../CoThemes";

/** the theme maps need at least this many themes with mentions (fewer: the themes panel says enough) */
export const THEME_MAP_MIN = 3;

const ThemesPanel = lazy(() => import("@/components/themes/ThemesPanel").then((m) => ({ default: m.ThemesPanel })));

/** Temi: the themes panel inside the workspace; the filter bar above (without Tema) reaches it with period/channel/brand. */
function ThemesTab({ projectId, payload, filters, reload, rows, prev, drill }: SectionCtx) {
  // memoised: ThemesPanel reloads whenever the filters object changes identity
  const analytics = useMemo(() => toAnalyticsFilters(filters), [filters.from, filters.to, filters.channel, filters.brand]); // eslint-disable-line react-hooks/exhaustive-deps
  const c = useMemo(() => untaggedCoverage(payload.rows, payload.themes.length), [payload.rows, payload.themes]);
  const insights = useMemo(() => themeInsights(rows, prev.rows, prev.has), [rows, prev]);
  const priority = useMemo(() => themePriority(rows, payload.themes), [rows, payload.themes]);
  const bySize = useMemo(() => priority.points.map((p) => p.theme), [priority]);
  const maps = priority.points.length >= THEME_MAP_MIN;
  return (
    <>
      <InsightBox insights={insights} filters={filters} drill={drill} />
      {maps && (
        <div className="mb-4 space-y-4">
          <LensCard title="Priorità dei temi"
            note="Ogni bolla è un tema: più a destra = più mention, più in alto = più mention negative, più grande = più reach. I confini sono le mediane dei temi mostrati: in alto a destra i temi su cui intervenire. Clicca una bolla per le mention.">
            <ThemePriority data={priority} drill={drill} />
          </LensCard>
          <LensCard title="Temi che viaggiano insieme" note="Una mention con più temi conta in ciascuno.">
            <CoThemes rows={rows} themes={bySize} drill={drill} />
          </LensCard>
        </div>
      )}
      <Suspense fallback={<div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento temi…</div>}>
        <ThemesPanel projectId={projectId} filters={analytics} onThemesChanged={reload} coverage={c ? { untagged: c.untagged, total: c.total } : undefined} />
      </Suspense>
    </>
  );
}

function CrossCard({ title, x, drill }: { title: string; x: CrossTab; drill: SectionCtx["drill"] }) {
  const rows: Cell[][] = x.labels.map((l, li) => [
    l, ...x.months.map((m, mi): Cell => {
      const rs: LensRow[] = x.cells[li][mi];
      return { v: formatInt(rs.length), rows: rs, title: `${l} · ${formatMonthIt(m)}` };
    }),
  ]);
  return (
    <LensCard title={title}>
      <DataTable title={title} drill={drill} head={["", ...x.months.map(formatMonthShortIt)]} numCols={x.months.map((_, i) => i + 1)} rows={rows} />
    </LensCard>
  );
}

/** Nel tempo e brand (the old Trend e brand page): brands, month by month, themes and products per month. */
function TrendTab({ rows, prev, filters, payload, drill, go, setTab }: SectionCtx) {
  const { me } = useAuthContext();
  const isAdmin = me?.user.role === "owner" || me?.user.role === "admin";
  const brandsState = brandsCardState(payload.brands, payload.rows);
  const ins = useMemo(() => autoInsights(rows, prev, filters, payload.days, payload.parents).trend, [rows, prev, filters, payload.days, payload.parents]);
  const months = monthsOf(rows);
  const bm = byMonth(rows);
  const monthRows: Cell[][] = months.map((m) => {
    const rs = bm.get(m) ?? [];
    const c = sc(rs);
    return [
      formatMonthShortIt(m),
      { v: formatInt(rs.length), rows: rs, title: `Mention · ${formatMonthIt(m)}` },
      { v: formatInt(c.positive), rows: rs.filter((r) => r.s === "positive"), title: `Positive · ${formatMonthIt(m)}` },
      { v: formatInt(c.neutral), rows: rs.filter((r) => r.s === "neutral"), title: `Neutre · ${formatMonthIt(m)}` },
      { v: formatInt(c.negative), rows: rs.filter((r) => r.s === "negative"), title: `Negative · ${formatMonthIt(m)}` },
      { v: net(c.positive, c.negative), rows: rs.filter((r) => r.s === "positive" || r.s === "negative"), title: `Positive e negative · ${formatMonthIt(m)}` },
      { v: pct(c.negative, rs.length), rows: rs.filter((r) => r.s === "negative"), title: `Negative · ${formatMonthIt(m)}` },
      { v: formatInt(sumReach(rs)), rows: rs.filter((r) => r.r > 0), title: `Mention con reach · ${formatMonthIt(m)}` },
    ];
  });
  const themes = payload.themes.length ? crossTab(rows, "t", months, 15) : null;
  const prods = payload.brands.length ? crossTab(rows, "pr", months, 15) : null;
  return (
    <div className="space-y-4">
      <InsightBox insights={ins} filters={filters} drill={drill} />
      <LensCard title="Brand più citati" note={brandsState === "ready" ? "Clicca una barra per le mention" : undefined}>
        {brandsState !== "ready" && (
          <div className="flex flex-wrap items-center gap-3">
            <p className="text-sm text-muted-foreground">
              {brandsState === "none" ? "Nessun brand: aggiungine uno per confrontarli." : "Nessuna mention cita i tuoi brand: controlla le parole chiave."}
              {!isAdmin && " Chiedi a un amministratore di aggiungerli."}
            </p>
            {isAdmin && <Button variant="outline" size="sm" onClick={() => go("brands")}>Configura i brand</Button>}
          </div>
        )}
        {brandsState === "ready" && <Bars rows={rows} by="pr" title="Brand" drill={drill} top={10} />}
      </LensCard>
      {brandsState === "ready" && (payload.themes.length > 0
        ? <BrandRadarCard rows={rows} brands={payload.brands} themes={payload.themes} drill={drill} />
        : <BrandRadarNoThemes onCreate={() => setTab("temi", "temi")} />)}
      <LensCard title="Andamento per mese">
        <DataTable title="Andamento per mese" drill={drill} numCols={[1, 2, 3, 4, 5, 6, 7]}
          head={["Mese", "Mention", "Positive", "Neutre", "Negative", "Sentiment netto", "% negative", "Reach"]} rows={monthRows} />
      </LensCard>
      {themes && themes.labels.length > 0 && <CrossCard title="Temi per mese (n. mention)" x={themes} drill={drill} />}
      {prods && prods.labels.length > 0 && <CrossCard title="Prodotti per mese" x={prods} drill={drill} />}
    </div>
  );
}

/** Temi e brand: tab «Temi» (themes panel) and tab «Nel tempo e brand» (the old Trend page). */
export function TemiSection(ctx: SectionCtx) {
  const tab = ctx.tabs.temi;
  const base = useId();
  return (
    <div>
      <Tabs label="Schede di Temi e brand" idBase={base} tabs={TEMI_TABS} selected={tab} onSelect={(t) => ctx.setTab("temi", t)} />
      <TabPanel idBase={base} id={tab}>
        {tab === "temi" ? <ThemesTab {...ctx} /> : <TrendTab {...ctx} />}
      </TabPanel>
    </div>
  );
}

import { useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { defaultFilters, untaggedThemes } from "@/lib/lens";
import type { LensFilters, LensPayload, LensRow } from "@/lib/lens";
import type { LensSection, PageTabs, SectionCtx, SetTab } from "./ctx";
import { LensFiltersBar } from "./LensFiltersBar";
import { UntaggedNotice } from "./UntaggedNotice";
import { DrawerState, PostDrawer } from "./PostDrawer";
import { SECTION_COMPONENTS } from "./sections";
import { staleThemeFilter } from "@/lib/lens/themesState";
import { filtersReducer, onThemesTab, sectionData, staleThreadFilters } from "./filtersState";
import { useLensData } from "./useLensData";

/** pages where the "no theme" tag makes no sense (empty web-analytics pages, report; and the Temi tab, see onThemesTab) */
const NO_NOTICE: ReadonlySet<LensSection> = new Set(["impatto", "traffico", "report"]);

type TabProps = { tabs: PageTabs; onTab: SetTab };

function Ready({ projectId, payload, section, onGo, onRefresh, tabs, onTab }: { projectId: number; payload: LensPayload; section: LensSection; onGo: SectionCtx["go"]; onRefresh: () => void } & TabProps) {
  const [filters, dispatch] = useReducer(filtersReducer, payload.days, (d): LensFilters => defaultFilters(d));
  const [drawer, setDrawer] = useState<DrawerState | null>(null);
  const [noticeClosed, setNoticeClosed] = useState(false);
  const rebuilding = !!payload.themes_rebuilding;
  // a theme renamed/removed by hand must not stay selected (0 rows while the select says «Tutti»)
  useEffect(() => {
    if (staleThemeFilter(filters, payload.themes, rebuilding)) dispatch({ type: "theme", value: "" });
  }, [filters, payload.themes, rebuilding]);
  // same for an «Account del post» no longer in the data and «Escludi i miei account» once the list is emptied
  useEffect(() => {
    const fix = staleThreadFilters(filters, payload.owners, payload.own_accounts);
    if (fix?.owner !== undefined) dispatch({ type: "owner", value: "" });
    if (fix?.excludeOwn !== undefined) dispatch({ type: "excludeOwn", value: false });
  }, [filters, payload.owners, payload.own_accounts]);
  const untaggedRaw = useMemo(() => untaggedThemes(payload.rows, payload.themes.length), [payload.rows, payload.themes]);
  const untagged = rebuilding ? (untaggedRaw ?? { count: 0, pct: 0 }) : untaggedRaw;
  const themesTab = onThemesTab(section, tabs);
  // on the Temi tab the Tema select is hidden: the section ignores it too (same rule as the counter)
  const data = useMemo(() => sectionData(payload.rows, filters, payload.days, themesTab, payload.own_accounts),
    [payload.rows, filters, payload.days, themesTab, payload.own_accounts]);
  const drill = useCallback((title: string, r: LensRow[]) => setDrawer({ title, rows: r }), []);
  const ctx: SectionCtx = { projectId, payload, rows: data.rows, prev: data.prev, filters: data.filters, drill, go: onGo, reload: onRefresh, tabs, setTab: onTab };
  const Section = SECTION_COMPONENTS[section];
  return (
    <div>
      <LensFiltersBar payload={payload} hideTheme={themesTab} filters={filters} shown={data.rows.length} dispatch={dispatch}
        notice={untagged && !noticeClosed && !NO_NOTICE.has(section) && !themesTab
          ? <UntaggedNotice {...untagged} rebuilding={rebuilding} onUpdate={() => onGo("temi")} onDismiss={() => setNoticeClosed(true)} /> : undefined} />
      <Section {...ctx} />
      <PostDrawer projectId={projectId} state={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}

/** The VeraLab-style workspace. Keep it mounted while the user switches `section` so the filters are kept. */
export function LensWorkspace({ projectId, section, onGo, tabs, onTab }: { projectId: number; section: LensSection; onGo: SectionCtx["go"] } & TabProps) {
  const { state, retry, refresh } = useLensData(projectId);
  if (state.status === "loading") {
    return (
      <div className="space-y-4" aria-busy="true">
        <Skeleton className="h-16 rounded-xl" />
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>
        <Skeleton className="h-64 rounded-xl" />
        {state.slow && <p className="text-xs text-muted-foreground">Sto ancora caricando… i dataset grandi richiedono qualche secondo.</p>}
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div className="rounded-2xl border border-border bg-card p-6" role="alert">
        <p className="mb-3 text-sm text-destructive">{state.message}</p>
        <Button size="sm" onClick={retry}>Riprova</Button>
      </div>
    );
  }
  if (state.payload.total === 0 || state.payload.rows.length === 0) {
    return (
      <div className="rounded-2xl border border-border bg-card p-8 text-center">
        <p className="mb-3 text-sm text-muted-foreground">Questo progetto non contiene ancora mention.</p>
        <Button size="sm" onClick={() => onGo("dati")}>Vai a Dati</Button>
      </div>
    );
  }
  return <Ready key={projectId} projectId={projectId} payload={state.payload} section={section} onGo={onGo} onRefresh={refresh} tabs={tabs} onTab={onTab} />;
}

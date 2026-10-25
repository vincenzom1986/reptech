import { useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { applyFilters, defaultFilters, previousWindow, untaggedThemes } from "@/lib/lens";
import type { LensFilters, LensPayload, LensRow } from "@/lib/lens";
import type { LensSection, SectionCtx } from "./ctx";
import { LensFiltersBar } from "./LensFiltersBar";
import { UntaggedNotice } from "./UntaggedNotice";
import { DrawerState, PostDrawer } from "./PostDrawer";
import { SECTION_COMPONENTS } from "./sections";
import { staleThemeFilter } from "@/lib/lens/themesState";
import { counterRows, filtersReducer } from "./filtersState";
import { useLensData } from "./useLensData";

/** pages where the "no theme" banner makes no sense (themes page itself, empty web-analytics pages, report) */
const NO_NOTICE: ReadonlySet<LensSection> = new Set(["temi", "impatto", "traffico", "report"]);

function Ready({ projectId, payload, section, onGo, onRefresh }: { projectId: number; payload: LensPayload; section: LensSection; onGo: SectionCtx["go"]; onRefresh: () => void }) {
  const [filters, dispatch] = useReducer(filtersReducer, payload.days, (d): LensFilters => defaultFilters(d));
  const [drawer, setDrawer] = useState<DrawerState | null>(null);
  const [noticeClosed, setNoticeClosed] = useState(false);
  const rebuilding = !!payload.themes_rebuilding;
  // a theme renamed/removed by hand must not stay selected (0 rows while the select says «Tutti»)
  useEffect(() => {
    if (staleThemeFilter(filters, payload.themes, rebuilding)) dispatch({ type: "theme", value: "" });
  }, [filters, payload.themes, rebuilding]);
  const untaggedRaw = useMemo(() => untaggedThemes(payload.rows, payload.themes.length), [payload.rows, payload.themes]);
  const untagged = rebuilding ? (untaggedRaw ?? { count: 0, pct: 0 }) : untaggedRaw;
  const rows = useMemo(() => applyFilters(payload.rows, filters), [payload.rows, filters]);
  const shown = useMemo(() => counterRows(payload.rows, filters, section === "temi").length, [payload.rows, filters, section]);
  const prev = useMemo(() => previousWindow(payload.rows, filters, payload.days), [payload.rows, filters, payload.days]);
  const drill = useCallback((title: string, r: LensRow[]) => setDrawer({ title, rows: r }), []);
  const ctx: SectionCtx = { projectId, payload, rows, prev, filters, drill, go: onGo, reload: onRefresh };
  const Section = SECTION_COMPONENTS[section];
  return (
    <div>
      <LensFiltersBar payload={payload} hideTheme={section === "temi"} filters={filters} shown={shown} dispatch={dispatch} />
      {untagged && !noticeClosed && !NO_NOTICE.has(section) && <UntaggedNotice {...untagged} rebuilding={rebuilding} onUpdate={() => onGo("temi")} onDismiss={() => setNoticeClosed(true)} />}
      <Section {...ctx} />
      <PostDrawer projectId={projectId} state={drawer} onClose={() => setDrawer(null)} />
    </div>
  );
}

/** The VeraLab-style workspace. Keep it mounted while the user switches `section` so the filters are kept. */
export function LensWorkspace({ projectId, section, onGo }: { projectId: number; section: LensSection; onGo: SectionCtx["go"] }) {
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
  return <Ready key={projectId} projectId={projectId} payload={state.payload} section={section} onGo={onGo} onRefresh={refresh} />;
}

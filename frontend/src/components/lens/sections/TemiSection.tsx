import { Suspense, lazy, useMemo } from "react";
import { toAnalyticsFilters, themeInsights, untaggedCoverage } from "@/lib/lens";
import { InsightBox } from "../InsightBox";
import type { SectionCtx } from "../ctx";

const ThemesPanel = lazy(() => import("@/components/themes/ThemesPanel").then((m) => ({ default: m.ThemesPanel })));

/** Temi inside the workspace: the filter bar above is the same as the other pages and its period/channel/brand reach the themes. */
export function TemiSection({ projectId, payload, filters, reload, rows, prev, drill }: SectionCtx) {
  // memoised: ThemesPanel reloads whenever the filters object changes identity
  const analytics = useMemo(() => toAnalyticsFilters(filters), [filters.from, filters.to, filters.channel, filters.brand]); // eslint-disable-line react-hooks/exhaustive-deps
  const c = useMemo(() => untaggedCoverage(payload.rows, payload.themes.length), [payload.rows, payload.themes]);
  const insights = useMemo(() => themeInsights(rows, prev.rows, prev.has), [rows, prev]);
  return (
    <>
    <InsightBox insights={insights} filters={filters} drill={drill} />
    <Suspense fallback={<div className="rounded-lg border border-border p-6 text-sm text-muted-foreground">Caricamento temi…</div>}>
      <ThemesPanel projectId={projectId} filters={analytics} onThemesChanged={reload} coverage={c ? { untagged: c.untagged, total: c.total } : undefined} />
    </Suspense>
    </>
  );
}

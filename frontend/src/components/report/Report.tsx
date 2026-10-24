import { AnalyticsFilters } from "../../api";
import { FiltersBar } from "../dashboard/Filters";
import { InsightPanel } from "./InsightPanel";
import { ExportPanel } from "./ExportPanel";

export function Report({
  projectId, filters, onFilters,
}: {
  projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void;
}) {
  return (
    <div className="space-y-4">
      <FiltersBar projectId={projectId} value={filters} onChange={onFilters}
        note="Export e insight usano tutti i filtri attivi: periodo, canale, spam, duplicati e brand." />
      <InsightPanel projectId={projectId} filters={filters} />
      <ExportPanel projectId={projectId} filters={filters} />
    </div>
  );
}

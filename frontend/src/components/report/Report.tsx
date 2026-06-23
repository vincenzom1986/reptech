import { AnalyticsFilters } from "../../api";
import { Filters } from "../dashboard/Filters";
import { InsightPanel } from "./InsightPanel";
import { ExportPanel } from "./ExportPanel";

export function Report({
  projectId, filters, onFilters, channels,
}: {
  projectId: number; filters: AnalyticsFilters; onFilters: (f: AnalyticsFilters) => void; channels: string[];
}) {
  return (
    <div className="space-y-4">
      <Filters value={filters} channels={channels} onChange={onFilters} />
      <InsightPanel projectId={projectId} filters={filters} />
      <ExportPanel projectId={projectId} filters={filters} />
    </div>
  );
}

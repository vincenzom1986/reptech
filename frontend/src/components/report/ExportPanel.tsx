import { AnalyticsFilters, exportUrl } from "../../api";

export function ExportPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2">Export</h3>
      <p className="text-xs text-gray-500 mb-2">Rispetta i filtri correnti (data/canale).</p>
      <div className="flex gap-2">
        <a className="bg-black text-white px-3 py-1 rounded text-sm" href={exportUrl(projectId, "xlsx", filters)}>
          Esporta Excel
        </a>
        <a className="border px-3 py-1 rounded text-sm" href={exportUrl(projectId, "csv", filters)}>
          Esporta CSV
        </a>
      </div>
    </div>
  );
}

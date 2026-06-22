import { AnalyticsFilters } from "../../api";

export function Filters({
  value, channels, onChange,
}: {
  value: AnalyticsFilters; channels: string[]; onChange: (f: AnalyticsFilters) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2 items-end mb-4">
      <label className="text-sm">
        Da
        <input type="date" className="border rounded px-2 py-1 ml-1"
          value={value.from ?? ""} onChange={(e) => onChange({ ...value, from: e.target.value || undefined })} />
      </label>
      <label className="text-sm">
        A
        <input type="date" className="border rounded px-2 py-1 ml-1"
          value={value.to ?? ""} onChange={(e) => onChange({ ...value, to: e.target.value || undefined })} />
      </label>
      <label className="text-sm">
        Canale
        <select className="border rounded px-2 py-1 ml-1"
          value={value.channel ?? ""} onChange={(e) => onChange({ ...value, channel: e.target.value || undefined })}>
          <option value="">Tutti</option>
          {channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
    </div>
  );
}

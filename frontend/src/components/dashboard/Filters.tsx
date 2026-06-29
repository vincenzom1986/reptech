import { AnalyticsFilters } from "@/api";
import { Input } from "@/components/ui/input";

export function Filters({
  value, channels, onChange,
}: { value: AnalyticsFilters; channels: string[]; onChange: (f: AnalyticsFilters) => void }) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="text-xs font-medium text-muted-foreground">
        Da
        <Input type="date" className="mt-1 h-9 w-40" value={value.from ?? ""}
          onChange={(e) => onChange({ ...value, from: e.target.value || undefined })} />
      </label>
      <label className="text-xs font-medium text-muted-foreground">
        A
        <Input type="date" className="mt-1 h-9 w-40" value={value.to ?? ""}
          onChange={(e) => onChange({ ...value, to: e.target.value || undefined })} />
      </label>
      <label className="text-xs font-medium text-muted-foreground">
        Canale
        <select className="mt-1 h-9 w-40 rounded-md border border-input bg-background px-3 text-sm"
          value={value.channel ?? ""} onChange={(e) => onChange({ ...value, channel: e.target.value || undefined })}>
          <option value="">Tutti</option>
          {channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
      <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-muted-foreground">
        <input
          type="checkbox"
          className="h-4 w-4 accent-primary"
          checked={value.exclude_spam !== false}
          onChange={(e) => onChange({ ...value, exclude_spam: e.target.checked })}
        />
        Escludi spam
      </label>
      <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-muted-foreground">
        <input
          type="checkbox"
          className="h-4 w-4 accent-primary"
          checked={value.exclude_duplicates !== false}
          onChange={(e) => onChange({ ...value, exclude_duplicates: e.target.checked })}
        />
        Escludi promo/duplicati
      </label>
    </div>
  );
}

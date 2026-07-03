import { AnalyticsFilters } from "@/api";
import { Input } from "@/components/ui/input";

export function Filters({
  value, channels, brands = [], onChange,
}: { value: AnalyticsFilters; channels: string[]; brands?: string[]; onChange: (f: AnalyticsFilters) => void }) {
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
      {brands.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-medium text-muted-foreground">Brand:</span>
          {["Tutti", ...brands].map((b, i) => {
            const val = i === 0 ? undefined : b;
            const active = (value.brand ?? undefined) === val;
            return (
              <button key={`${i}-${b}`} type="button" onClick={() => onChange({ ...value, brand: val })}
                className={`rounded-full border px-2.5 py-0.5 text-xs ${active
                  ? "border-primary bg-primary/10 font-medium text-primary"
                  : "border-border text-muted-foreground hover:bg-muted"}`}>
                {b}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

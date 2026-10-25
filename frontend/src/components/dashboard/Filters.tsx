import { useEffect, useState } from "react";
import { AnalyticsFilters, getAnalyticsOverview, getIndexConfig } from "@/api";
import { Input } from "@/components/ui/input";

export function Filters({
  value, channels, brands = [], onChange,
}: { value: AnalyticsFilters; channels: string[]; brands?: string[]; onChange: (f: AnalyticsFilters) => void }) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground">
        Da
        <Input type="date" className="mt-1 h-9 w-40" value={value.from ?? ""}
          onChange={(e) => onChange({ ...value, from: e.target.value || undefined })} />
      </label>
      <label className="flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground">
        A
        <Input type="date" className="mt-1 h-9 w-40" value={value.to ?? ""}
          onChange={(e) => onChange({ ...value, to: e.target.value || undefined })} />
      </label>
      <label className="flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground">
        Canale
        <select className="mt-1 h-9 w-40 rounded-[9px] border border-input bg-background px-3 text-[13px] font-normal normal-case tracking-normal text-foreground focus-visible:border-ring focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/15"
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
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Brand">
          <span className="text-xs font-medium text-muted-foreground">Brand:</span>
          {["Tutti", ...brands].map((b, i) => {
            const val = i === 0 ? undefined : b;
            const active = (value.brand ?? undefined) === val;
            return (
              <button key={`${i}-${b}`} type="button" aria-pressed={active} onClick={() => onChange({ ...value, brand: val })}
                className={`rounded-full border px-2.5 py-0.5 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${active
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

function useFilterOptions(projectId: number, channels?: string[], brands?: string[]) {
  const [fetchedChannels, setFetchedChannels] = useState<string[]>([]);
  const [fetchedBrands, setFetchedBrands] = useState<string[]>([]);
  const needChannels = channels === undefined;
  const needBrands = brands === undefined;

  useEffect(() => {
    if (!needChannels) return;
    let cancelled = false;
    getAnalyticsOverview(projectId, {})
      .then((o) => {
        if (cancelled) return;
        setFetchedChannels(o.channel_breakdown.map((c) => c.channel).filter((c): c is string => !!c));
      })
      .catch(() => { if (!cancelled) setFetchedChannels([]); });
    return () => { cancelled = true; };
  }, [projectId, needChannels]);

  useEffect(() => {
    if (!needBrands) return;
    let cancelled = false;
    getIndexConfig(projectId)
      .then((c) => { if (!cancelled) setFetchedBrands((c.tracked_brands ?? []).map((b) => b.name)); })
      .catch(() => { if (!cancelled) setFetchedBrands([]); });
    return () => { cancelled = true; };
  }, [projectId, needBrands]);

  return { channels: channels ?? fetchedChannels, brands: brands ?? fetchedBrands };
}

// The same sticky, opaque bar in every section where the global filters apply.
// The scroll container has p-6: -top-6/-mt-6/pt-8 make the bar stick flush to the top, with no gap for content to show through.
export function FiltersBar({
  projectId, value, onChange, channels, brands, note,
}: {
  projectId: number; value: AnalyticsFilters; onChange: (f: AnalyticsFilters) => void;
  channels?: string[]; brands?: string[]; note?: string;
}) {
  const opts = useFilterOptions(projectId, channels, brands);
  return (
    <div className="sticky -top-6 z-10 -mx-6 -mt-6 border-b border-border bg-background/90 px-6 pb-3 pt-8 backdrop-blur">
      <Filters value={value} channels={opts.channels} brands={opts.brands} onChange={onChange} />
      {note && <p className="mt-1 text-[11px] text-muted-foreground">{note}</p>}
    </div>
  );
}

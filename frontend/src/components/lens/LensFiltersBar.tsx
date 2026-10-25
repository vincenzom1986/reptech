import { useMemo } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatInt } from "@/lib/formatNumber";
import { defaultFilters, periodOptions, quickRange, rangeForPeriod } from "@/lib/lens";
import type { Days, LensFilters, LensPayload, LensRow } from "@/lib/lens";
import type { FilterAction } from "./filtersState";

const SELECT_CLS = "mt-1 h-9 rounded-[9px] border border-input bg-background px-3 text-[13px] font-normal normal-case tracking-normal text-foreground focus-visible:border-ring focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/15";
const LABEL_CLS = "flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground";

function Select({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className={LABEL_CLS}>
      {label}
      <select className={`${SELECT_CLS} max-w-[230px]`} value={value} onChange={(e) => onChange(e.target.value)}>{children}</select>
    </label>
  );
}

/** VeraLab filter bar. Controlled: `filters` + `dispatch` (see filtersState.ts). `allRows` feeds the period options. */
export function LensFiltersBar({ payload, allRows, filters, shown, dispatch }: {
  payload: LensPayload; allRows: LensRow[]; filters: LensFilters; shown: number; dispatch: (a: FilterAction) => void;
}) {
  const days: Days = payload.days;
  const periods = useMemo(() => periodOptions(allRows), [allRows]);
  const hasCustom = periods.some((p) => p.value === "custom");
  return (
    <div className="sticky -top-6 z-10 -mx-6 -mt-6 mb-4 border-b border-border bg-background/90 px-6 pb-3 pt-8 backdrop-blur">
      <div className="flex flex-wrap items-end gap-x-3 gap-y-2" role="group" aria-label="Filtri">
        <Select label="Periodo" value={filters.period} onChange={(period) => dispatch({ type: "period", period, range: rangeForPeriod(period, days) })}>
          {periods.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
          {!hasCustom && filters.period === "custom" && <option value="custom">Personalizzato</option>}
        </Select>
        <label className={LABEL_CLS}>
          Dal
          <Input type="date" className="mt-1 h-9 w-40" value={filters.from} onChange={(e) => dispatch({ type: "from", value: e.target.value })} />
        </label>
        <label className={LABEL_CLS}>
          Al
          <Input type="date" className="mt-1 h-9 w-40" value={filters.to} onChange={(e) => dispatch({ type: "to", value: e.target.value })} />
        </label>
        <div className="flex gap-1.5" role="group" aria-label="Intervalli rapidi">
          {[7, 14, 30, 90].map((n) => (
            <Button key={n} type="button" variant="outline" size="sm" onClick={() => dispatch({ type: "quick", range: quickRange(n, days) })}>{n} gg</Button>
          ))}
        </div>
        <Select label="Canale" value={filters.channel} onChange={(value) => dispatch({ type: "channel", value })}>
          <option value="">Tutti</option>
          {payload.channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
        {payload.themes.length > 0 && (
          <Select label="Topic" value={filters.theme} onChange={(value) => dispatch({ type: "theme", value })}>
            <option value="">Tutti</option>
            {payload.themes.map((t) => <option key={t} value={t}>{t}</option>)}
          </Select>
        )}
        {payload.brands.length > 0 && (
          <Select label="Prodotto" value={filters.brand} onChange={(value) => dispatch({ type: "brand", value })}>
            <option value="">Tutti</option>
            {payload.brands.map((b) => <option key={b} value={b}>{b}</option>)}
          </Select>
        )}
        <Button type="button" variant="outline" size="sm" onClick={() => dispatch({ type: "reset", filters: defaultFilters(days) })}>Reset</Button>
        <span className="ml-auto self-center text-xs text-muted-foreground" aria-live="polite">{formatInt(shown)} mention su {formatInt(payload.total)}</span>
      </div>
    </div>
  );
}

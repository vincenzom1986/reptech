import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DateFieldIt } from "./DateFieldIt";
import { formatInt } from "@/lib/formatNumber";
import { defaultFilters, quickRange, rangeForPeriod } from "@/lib/lens";
import type { Days, LensFilters, LensPayload } from "@/lib/lens";
import { activeQuick, datasetStartNote } from "./filtersState";
import type { FilterAction } from "./filtersState";

const UNDATED_NOTE = "Queste mention non hanno una data di pubblicazione, quindi non si possono collocare nel tempo: restano fuori dai grafici e dai conteggi per periodo.";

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

const QUICK: { key: 7 | 14 | 30 | 90 | "all" | "custom"; label: string }[] = [
  { key: 7, label: "7 gg" }, { key: 14, label: "14 gg" }, { key: 30, label: "30 gg" }, { key: 90, label: "90 gg" },
  { key: "all", label: "Tutto" }, { key: "custom", label: "Personalizzato" },
];

/** VeraLab filter bar, one row: period buttons (7/14/30/90 gg, Tutto, Personalizzato → Dal/Al), Canale, Tema, Prodotto, Reset.
 *  Controlled: `filters` + `dispatch` (see filtersState.ts). */
export function LensFiltersBar({ payload, filters, shown, dispatch, hideTheme }: {
  payload: LensPayload; filters: LensFilters; shown: number; dispatch: (a: FilterAction) => void;
  /** the page does not use the Tema filter (e.g. Temi, which is about the themes themselves) */
  hideTheme?: boolean;
}) {
  const days: Days = payload.days;
  const current = activeQuick(filters, days);
  // "Personalizzato" stays open while the user edits the dates, even if they happen to match a preset.
  const [customOpen, setCustomOpen] = useState(current === "custom");
  const showCustom = customOpen || current === "custom";
  // On a short dataset 30 and 90 gg give the same range: keep highlighting the button the user pressed while its range still holds.
  const [picked, setPicked] = useState<7 | 14 | 30 | 90 | null>(null);
  const pickedStillHolds = picked !== null && (() => {
    const [from, to] = quickRange(picked, days);
    return filters.from === from && filters.to === to;
  })();
  const active = showCustom ? "custom" : pickedStillHolds ? picked : current;
  const note = datasetStartNote(filters, days);
  const pick = (key: (typeof QUICK)[number]["key"]) => {
    if (key === "custom") { setCustomOpen(true); return; }
    setCustomOpen(false);
    setPicked(key === "all" ? null : key);
    if (key === "all") dispatch({ type: "period", period: "", range: rangeForPeriod("", days) });
    else dispatch({ type: "quick", range: quickRange(key, days) });
  };
  return (
    <div className="sticky -top-6 z-10 -mx-6 -mt-6 mb-4 border-b border-border bg-background/90 px-6 pb-3 pt-8 backdrop-blur">
      <div className="flex flex-wrap items-end gap-x-3 gap-y-2" role="group" aria-label="Filtri">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Periodo">
          {QUICK.map((q) => (
            <Button key={String(q.key)} type="button" variant={active === q.key ? "secondary" : "outline"} size="sm"
              className={active === q.key ? "ring-1 ring-[hsl(var(--primary-2))]" : undefined}
              aria-pressed={active === q.key ? "true" : "false"} onClick={() => pick(q.key)}>{q.label}</Button>
          ))}
        </div>
        {showCustom && (
          <>
            <DateFieldIt label="Dal" value={filters.from} onChange={(value) => dispatch({ type: "from", value })} />
            <DateFieldIt label="Al" value={filters.to} onChange={(value) => dispatch({ type: "to", value })} />
          </>
        )}
        <Select label="Canale" value={filters.channel} onChange={(value) => dispatch({ type: "channel", value })}>
          <option value="">Tutti</option>
          {payload.channels.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
        {payload.themes.length > 0 && !hideTheme && (
          <Select label="Tema" value={filters.theme} onChange={(value) => dispatch({ type: "theme", value })}>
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
        <Button type="button" variant="outline" size="sm" onClick={() => { setCustomOpen(false); setPicked(null); dispatch({ type: "reset", filters: defaultFilters(days) }); }}>Reset</Button>
        <span className="ml-auto self-center text-xs text-muted-foreground" aria-live="polite">{formatInt(shown)} mention con data su {formatInt(payload.total)}
          {payload.undated > 0 && (
            <span title={UNDATED_NOTE}>
              {" "}· altre {formatInt(payload.undated)} senza data (escluse dai grafici)
              <span className="sr-only"> {UNDATED_NOTE}</span>
            </span>
          )}
        </span>
      </div>
      {note && <p className="mt-1.5 text-[11.5px] text-muted-foreground">{note}</p>}
    </div>
  );
}

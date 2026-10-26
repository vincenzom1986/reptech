import { useState } from "react";
import { Button } from "@/components/ui/button";
import { DateFieldIt } from "./DateFieldIt";
import { formatInt } from "@/lib/formatNumber";
import { defaultFilters, quickRange, rangeForPeriod } from "@/lib/lens";
import type { ContentFilter, Days, LensFilters, LensPayload } from "@/lib/lens";
import { activeQuick, counterText, datasetStartNote } from "./filtersState";
import type { FilterAction } from "./filtersState";

const UNDATED_NOTE = "Queste mention non hanno una data di pubblicazione, quindi non si possono collocare nel tempo: restano fuori dai grafici e dai conteggi per periodo.";

const SELECT_CLS = "mt-1 h-9 rounded-[9px] border border-input bg-background px-3 text-[13px] font-normal normal-case tracking-normal text-foreground focus-visible:border-ring focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/15";
const LABEL_CLS = "flex flex-col text-[10.5px] font-semibold uppercase tracking-[0.06em] text-muted-foreground";

function Select({ label, value, onChange, children, narrow }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode; narrow?: boolean }) {
  return (
    <label className={LABEL_CLS}>
      {label}
      <select className={`${SELECT_CLS} ${narrow ? "max-w-[170px]" : "max-w-[230px]"}`} value={value} onChange={(e) => onChange(e.target.value)}>{children}</select>
    </label>
  );
}

export const CONTENT_OPTIONS: { value: ContentFilter; label: string }[] = [
  { value: "", label: "Tutto" }, { value: "posts", label: "Solo post" }, { value: "comments", label: "Solo commenti" },
];

/** Contenuto · Account del post · Escludi i miei account: one compact group that wraps as a unit */
function ThreadFilters({ payload, filters, dispatch }: { payload: LensPayload; filters: LensFilters; dispatch: (a: FilterAction) => void }) {
  const owners = payload.owners ?? [];
  const own = payload.own_accounts ?? [];
  const excluded = !!filters.excludeOwn;
  return (
    <div className="flex flex-wrap items-end gap-x-3 gap-y-2" role="group" aria-label="Post e commenti">
      <Select narrow label="Contenuto" value={filters.content ?? ""} onChange={(value) => dispatch({ type: "content", value: value as ContentFilter })}>
        {CONTENT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </Select>
      {owners.length > 0 && (
        <Select narrow label="Account del post" value={filters.owner ?? ""} onChange={(value) => dispatch({ type: "owner", value })}>
          <option value="">Tutti</option>
          {owners.map((o) => <option key={o.k} value={o.k}>{`@${o.n} (${formatInt(o.c)})`}</option>)}
        </Select>
      )}
      {own.length > 0 && (
        <Button type="button" size="sm" variant={excluded ? "secondary" : "outline"} className={excluded ? "ring-1 ring-[hsl(var(--primary-2))]" : undefined}
          aria-pressed={excluded ? "true" : "false"} title={`Nasconde i post e le risposte di ${own.map((a) => `@${a}`).join(", ")}; i commenti dei clienti restano`}
          onClick={() => dispatch({ type: "excludeOwn", value: !excluded })}>Escludi i miei account</Button>
      )}
    </div>
  );
}

const QUICK: { key: 7 | 14 | 30 | 90 | "all" | "custom"; label: string }[] = [
  { key: 7, label: "7 gg" }, { key: 14, label: "14 gg" }, { key: 30, label: "30 gg" }, { key: 90, label: "90 gg" },
  { key: "all", label: "Tutto" }, { key: "custom", label: "Personalizzato" },
];

/** VeraLab filter bar, one row: period buttons (7/14/30/90 gg, Tutto, Personalizzato → Dal/Al), Canale, Tema, Prodotto,
 *  Contenuto / Account del post / Escludi i miei account, Azzera filtri.
 *  Controlled: `filters` + `dispatch` (see filtersState.ts). */
export function LensFiltersBar({ payload, filters, shown, dispatch, hideTheme, notice }: {
  payload: LensPayload; filters: LensFilters; shown: number; dispatch: (a: FilterAction) => void;
  /** the page does not use the Tema filter (e.g. Temi, which is about the themes themselves) */
  hideTheme?: boolean;
  /** small tag shown in the row (e.g. «68% senza tema») */
  notice?: React.ReactNode;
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
  const counter = counterText(shown, payload.total);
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
        <ThreadFilters payload={payload} filters={filters} dispatch={dispatch} />
        <Button type="button" variant="outline" size="sm" onClick={() => { setCustomOpen(false); setPicked(null); dispatch({ type: "reset", filters: defaultFilters(days) }); }}>Azzera filtri</Button>
        {notice}
        {/* live region always mounted (empty when there is nothing to say) so that changes are announced */}
        <span className="ml-auto self-center text-xs text-muted-foreground" aria-live="polite">
          {counter}
          {payload.undated > 0 && (
            <span title={UNDATED_NOTE}>
              {counter && " \u00b7 "}{formatInt(payload.undated)} mention senza data, escluse dai grafici
              <span className="sr-only"> {UNDATED_NOTE}</span>
            </span>
          )}
        </span>
      </div>
      {note && <p className="mt-1.5 text-[11.5px] text-muted-foreground">{note}</p>}
    </div>
  );
}

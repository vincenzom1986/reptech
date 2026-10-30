import { useMemo, type ReactNode } from "react";
import { formatRangeIt } from "@/lib/dateIt";
import type { AnalyticsFilters } from "@/api";
import { ExportPanel } from "@/components/report/ExportPanel";
import { InsightPanel } from "@/components/report/InsightPanel";
import { inBrief, openTarget, type BriefItem } from "@/lib/lens/briefing";
import { autoInsights } from "@/lib/lens/insights";
import { themeInsights } from "@/lib/lens/themeInsights";
import { toAnalyticsFilters } from "@/lib/lens/themeFilters";
import { LensCard } from "../LensCard";
import { InsightLine } from "../InsightBox";
import { AskCard } from "./AskCard";
import type { SectionCtx } from "../ctx";

/** Usage: <InBrief items={inBrief(...)} drill={ctx.drill} open={(t) => …} />
 *  «In breve»: one sentence per section of the menu, with its "vedi mention →" and a «Vai alla sezione» button. */
export function InBrief({ items, drill, open }: { items: BriefItem[]; drill: SectionCtx["drill"]; open: (t: BriefItem["target"]) => void }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">Nessun insight con questi filtri: allarga il periodo o azzerali.</p>;
  return (
    // role="list": Safari drops the list semantics of a list-none <ul>
    <ul role="list" className="m-0 list-none space-y-3 p-0 text-sm leading-relaxed">
      {items.map((it) => (
        <li key={it.id}>
          <span className="mr-1.5 font-semibold text-foreground">{it.label}:</span>
          <InsightLine ins={it.insight} drill={drill} />
          <button type="button" className="ml-2 whitespace-nowrap text-[11.5px] font-bold text-[hsl(var(--primary-2))] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            aria-label={`Vai alla sezione ${it.label}`} onClick={() => open(it.target)}>Vai alla sezione →</button>
        </li>
      ))}
    </ul>
  );
}

/** the four blocks of the Report, in this order; one title and one card each */
export function ReportLayout({ title, brief, analyst, exports, ask }: { title: string; brief: ReactNode; analyst: ReactNode; exports: ReactNode; ask: ReactNode }) {
  return (
    <div className="space-y-4">
      <LensCard title={title} note="Una frase per sezione, calcolata sui filtri attivi. «Vai alla sezione» apre la pagina con i dettagli.">{brief}</LensCard>
      <LensCard title="Analisi dell'analista">{analyst}</LensCard>
      <LensCard title="Esportazioni">{exports}</LensCard>
      {ask}
    </div>
  );
}

/** Report completo: «In breve» (one sentence per section) → analysis by the analyst → exports → «Chiedi ai dati». */
export function ReportSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, projectId, go, setTab } = ctx;
  const items = useMemo(
    () => inBrief(autoInsights(rows, prev, filters, payload.days, payload.parents, payload.owners), themeInsights(rows, prev.rows, prev.has), rows),
    [rows, prev, filters, payload.days, payload.parents, payload.owners],
  );
  const af: AnalyticsFilters = toAnalyticsFilters(filters);
  return (
    <ReportLayout
      title={`In breve${filters.from && filters.to ? ` · ${formatRangeIt(filters.from, filters.to)}` : ""}`}
      brief={<InBrief items={items} drill={drill} open={(t) => openTarget(t, go, setTab)} />}
      analyst={<InsightPanel embedded projectId={projectId} filters={af} dataRange={payload.days ? { first: payload.days.first, last: payload.days.last } : undefined} />}
      exports={<ExportPanel embedded projectId={projectId} filters={af} />}
      ask={<AskCard projectId={projectId} filters={af} />}
    />
  );
}

import { formatRangeIt } from "@/lib/dateIt";
import type { AnalyticsFilters } from "@/api";
import { ExportPanel } from "@/components/report/ExportPanel";
import { InsightPanel } from "@/components/report/InsightPanel";
import { autoInsights } from "@/lib/lens/insights";
import type { InsightSection } from "@/lib/lens/insights";
import { toAnalyticsFilters } from "@/lib/lens/themeFilters";
import { LensCard } from "../LensCard";
import { AskCard } from "./AskCard";
import type { SectionCtx } from "../ctx";
import { InsightList } from "./convCommon";

const BLOCKS: [InsightSection, string][] = [
  ["sintesi", "Sintesi"], ["positivo", "Positivo"], ["neutro", "Neutro"], ["negativo", "Negativo"],
  ["conversazioni", "Conversazioni rilevanti"], ["community", "Community"], ["trend", "Trend e brand"], ["impatto", "Social e sito a confronto"],
];

export function ReportSection(ctx: SectionCtx) {
  const { rows, prev, filters, payload, drill, projectId } = ctx;
  const ins = autoInsights(rows, prev, filters, payload.days, payload.parents);
  const af: AnalyticsFilters = toAnalyticsFilters(filters);
  return (
    <div className="space-y-4">
      <LensCard title={`Insight automatici${filters.from && filters.to ? ` · ${formatRangeIt(filters.from, filters.to)}` : ""}`}
        note="Ricalcolati sui filtri attivi. Clicca «vedi mention» per aprire le mention di riferimento.">
        <div className="space-y-5">
          {BLOCKS.map(([k, label]) => (
            <div key={k}>
              <h3 className="mb-1.5 text-sm font-bold">{label}</h3>
              <InsightList insights={ins[k]} drill={drill} />
            </div>
          ))}
        </div>
      </LensCard>
      <LensCard title="Esportazioni"><ExportPanel projectId={projectId} filters={af} /></LensCard>
      <LensCard title="Analisi dell'analista"><InsightPanel projectId={projectId} filters={af} dataRange={payload.days ? { first: payload.days.first, last: payload.days.last } : undefined} /></LensCard>
      <AskCard projectId={projectId} filters={af} />
    </div>
  );
}

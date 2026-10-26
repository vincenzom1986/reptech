import { formatRangeIt } from "@/lib/dateIt";
import type { LensFilters } from "@/lib/lens/filters";
import { insightText, MAX_INSIGHTS, type Insight } from "@/lib/lens/insights";
import type { LensRow } from "@/lib/lens/types";

type Drill = (title: string, rows: LensRow[]) => void;

/** accessible name of a «vedi mention →» button: the start of its sentence, so a list of them is not "vedi mention" ×N */
export function seeMentionsLabel(ins: Insight): string {
  const t = insightText(ins).trim();
  return `Vedi le mention: ${t.length > 60 ? `${t.slice(0, 60).trimEnd()}…` : t}`;
}

/** Usage: <InsightLine ins={i} drill={ctx.drill} /> — one sentence with its bold parts and, when it has rows,
 *  the "vedi mention →" button that opens the drawer. Shared by the Insight box and the Report «In breve». */
export function InsightLine({ ins, drill }: { ins: Insight; drill: Drill }) {
  return (
    <>
      {ins.parts.map((p, j) => (typeof p === "string" ? <span key={j}>{p}</span> : <b key={j} className="text-foreground">{p.b}</b>))}
      {ins.rows && ins.rows.length > 0 && (
        <button type="button" className="ml-1.5 whitespace-nowrap text-[11.5px] font-bold text-[hsl(var(--primary-2))] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          aria-label={seeMentionsLabel(ins)} onClick={() => drill(ins.title ?? "Insight", ins.rows!)}>vedi mention →</button>
      )}
    </>
  );
}

/** Usage: <InsightBox insights={ins.sintesi} filters={ctx.filters} drill={ctx.drill} />
 *  The "INSIGHT" card: at most MAX_INSIGHTS bullets (the lists are already in priority order). Nothing when empty. */
export function InsightBox({ insights, filters, drill }: {
  insights: Insight[]; filters: LensFilters; drill: Drill;
}) {
  if (!insights.length) return null;
  return (
    <section className="mb-4 rounded-2xl border border-primary/20 bg-gradient-to-br from-card via-primary/5 to-[hsl(var(--primary-2))]/10 p-5" aria-label="Insight">
      <div className="mb-2.5 flex flex-wrap items-center gap-2.5">
        <span className="font-display text-base font-semibold text-foreground">Insight</span>
        <small className="text-xs text-muted-foreground">Calcolati sui filtri attivi · {formatRangeIt(filters.from, filters.to)}</small>
      </div>
      <ul className="m-0 list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
        {insights.slice(0, MAX_INSIGHTS).map((ins, i) => <li key={i}><InsightLine ins={ins} drill={drill} /></li>)}
      </ul>
    </section>
  );
}

import type { LensFilters } from "@/lib/lens/filters";
import type { Insight } from "@/lib/lens/insights";
import type { LensRow } from "@/lib/lens/types";

/** Usage: <InsightBox insights={ins.sintesi} filters={ctx.filters} drill={ctx.drill} />
 *  The "INSIGHT" card: bullets with bold parts and a "vedi post →" button that opens the drawer. */
export function InsightBox({ insights, filters, drill }: {
  insights: Insight[]; filters: LensFilters; drill: (title: string, rows: LensRow[]) => void;
}) {
  if (!insights.length) return null;
  return (
    <section className="mb-4 rounded-2xl border border-primary/20 bg-gradient-to-br from-card via-primary/5 to-[hsl(var(--primary-2))]/10 p-5" aria-label="Insight">
      <div className="mb-2.5 flex flex-wrap items-center gap-2.5">
        <span className="inline-block rounded-full px-2.5 py-1 text-[10.5px] font-bold uppercase tracking-[0.07em] text-white"
          style={{ background: "linear-gradient(135deg, hsl(var(--primary)), hsl(var(--primary-2)))" }}>Insight</span>
        <small className="text-xs text-muted-foreground">Calcolati sui filtri attivi · {filters.from} → {filters.to}</small>
      </div>
      <ul className="m-0 list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
        {insights.map((ins, i) => (
          <li key={i}>
            {ins.parts.map((p, j) => (typeof p === "string" ? <span key={j}>{p}</span> : <b key={j} className="text-foreground">{p.b}</b>))}
            {ins.rows && ins.rows.length > 0 && (
              <button type="button" className="ml-1.5 whitespace-nowrap text-[11.5px] font-bold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => drill(ins.title ?? "Insight", ins.rows!)}>vedi post →</button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

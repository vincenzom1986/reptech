import type { RdiCase, RdiTask } from "@/api";
import { Button, StatusBadge, typography } from "@/design-system";
import { cn } from "@/lib/utils";
import { fmtValue } from "./format";
import { FILTER_LABEL, type Filter, caseMetric, filterCases } from "./reviewKeys";

/** Elenco dei casi incerti (dal più incerto) con i filtri «Da rivedere», «Disaccordo», «Rivisti».
 *  Gli id dei post possono ripetersi: la chiave di riga è la posizione nel test (`index`), e solo la prima
 *  riga con l'id aperto è marcata come corrente (le decisioni del server sono per id). */
export function ReviewQueue({ task, cases, filter, onFilter, selected, onSelect, names = {} }: {
  task: RdiTask; names?: Record<string, string>; cases: RdiCase[]; filter: Filter; onFilter: (f: Filter) => void; selected: string | null; onSelect: (id: string) => void;
}) {
  const shown = filterCases(cases, filter);
  const currentIndex = cases.find((c) => c.post_id === selected)?.index;
  return (
    <div className="flex min-h-0 flex-col gap-2 rounded-lg border bg-card p-3 shadow-[var(--shadow-card)]">
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtro dei casi">
        {(Object.keys(FILTER_LABEL) as Filter[]).map((f) => (
          <Button key={f} size="sm" variant={f === filter ? "default" : "outline"} aria-pressed={f === filter} onClick={() => onFilter(f)}>
            {`${FILTER_LABEL[f]} ${filterCases(cases, f).length}`}
          </Button>
        ))}
      </div>
      <p className={typography.caption}>Ordinati dal più incerto</p>
      {shown.length === 0 ? <p className={cn(typography.muted, "py-4")}>Nessun caso con questo filtro.</p> : (
        <ol className="max-h-[60vh] space-y-1 overflow-y-auto" aria-label="Casi incerti">
          {shown.map((c) => {
            const open = c.index === currentIndex;
            return (
              <li key={`${c.index}-${c.post_id}`}>
                <button type="button" aria-current={open ? "true" : undefined} onClick={() => onSelect(c.post_id)}
                  className={cn("w-full rounded-md px-2.5 py-2 text-left hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    open && "bg-accent ring-1 ring-primary/40")}>
                  <span className="sr-only">{`#${c.post_id} `}</span>
                  <span className="line-clamp-2 text-xs leading-snug">{c.text}</span>
                  <span className="mt-1 flex items-center justify-between gap-2">
                    <span className={typography.caption}>{`Modello: ${fmtValue(task, c.model, names)}`}</span>
                    <span className={cn(typography.caption, "tabular-nums")}>{caseMetric(task, c)}</span>
                  </span>
                  {(c.disagreement || c.decision) && (
                    <span className="mt-1 flex flex-wrap gap-1">
                      {c.disagreement && <StatusBadge variant="warning">disaccordo</StatusBadge>}
                      {c.decision && <StatusBadge variant="success">{`rivisto · ${c.decision.confirmed_model ? "confermato" : "corretto"}`}</StatusBadge>}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

import { Check } from "lucide-react";
import type { RdiRun } from "@/api";
import { cn } from "@/lib/utils";
import { STEPS, type Step, lockedReason, stepState, stepTarget } from "./steps";

/** Stepper 1 Dati → 2 Elaborazione → 3 Revisione → 4 Consegna: si torna ai passi fatti, non si salta avanti.
 *  I passi bloccati restano raggiungibili con Tab (`aria-disabled`) e dicono quando si aprono. */
export function Stepper({ current, run, onStep }: { current: Step; run: RdiRun | null; onStep: (s: Step) => void }) {
  return (
    <nav aria-label="Passi del giro"><ol className="flex flex-wrap items-center gap-1 pb-3">
      {STEPS.map((label, i) => {
        const s = i as Step;
        const st = stepState(s, current, run);
        const locked = lockedReason(s, run);
        const reasonId = locked ? `rdi-step-locked-${i}` : undefined;
        return (
          <li key={label} className="flex items-center gap-1">
            {i > 0 && <span className="h-px w-6 bg-border" aria-hidden="true" />}
            <button type="button" aria-disabled={locked ? true : undefined} aria-describedby={reasonId} title={locked ?? undefined}
              aria-current={st === "current" ? "step" : undefined}
              onClick={() => { const t = stepTarget(s, current, run); if (t !== null) onStep(t); }}
              className={cn("flex items-center gap-2 rounded-full px-3 py-1 text-sm",
                st === "current" ? "bg-primary text-primary-foreground" : st === "done" ? "text-primary hover:bg-accent" : "text-muted-foreground",
                locked && "cursor-not-allowed opacity-60")}>
              <span className={cn("grid h-5 w-5 place-items-center rounded-full border text-xs",
                st === "current" ? "border-primary-foreground" : st === "done" ? "border-primary" : "border-border")}>
                {st === "done" ? <Check className="h-3 w-3" aria-hidden="true" /> : i + 1}
              </span>
              {label}
            </button>
            {locked && <span id={reasonId} className="sr-only">{locked}</span>}
          </li>
        );
      })}
    </ol></nav>
  );
}

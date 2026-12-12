import { Check } from "lucide-react";
import type { RdiRun } from "@/api";
import { cn } from "@/lib/utils";
import { STEPS, type Step, canOpen, stepState } from "./steps";

/** Stepper 1 Dati → 2 Elaborazione → 3 Revisione → 4 Consegna: si torna ai passi fatti, non si salta avanti. */
export function Stepper({ current, run, onStep }: { current: Step; run: RdiRun | null; onStep: (s: Step) => void }) {
  return (
    <ol className="flex flex-wrap items-center gap-1 pb-3" aria-label="Passi del giro">
      {STEPS.map((label, i) => {
        const s = i as Step;
        const st = stepState(s, current, run);
        const open = canOpen(s, run);
        return (
          <li key={label} className="flex items-center gap-1">
            {i > 0 && <span className="h-px w-6 bg-border" aria-hidden="true" />}
            <button type="button" disabled={!open} aria-current={st === "current" ? "step" : undefined} onClick={() => onStep(s)}
              className={cn("flex items-center gap-2 rounded-full px-3 py-1 text-sm",
                st === "current" ? "bg-primary text-primary-foreground" : st === "done" ? "text-primary hover:bg-accent" : "text-muted-foreground",
                !open && "cursor-not-allowed opacity-60")}>
              <span className={cn("grid h-5 w-5 place-items-center rounded-full border text-xs",
                st === "current" ? "border-primary-foreground" : st === "done" ? "border-primary" : "border-border")}>
                {st === "done" ? <Check className="h-3 w-3" aria-hidden="true" /> : i + 1}
              </span>
              {label}
            </button>
          </li>
        );
      })}
    </ol>
  );
}

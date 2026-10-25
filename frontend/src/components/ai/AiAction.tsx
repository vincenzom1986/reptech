import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AiEstimate, estimateAi } from "@/api";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { AiFeature, capWarningText, formatEstimate } from "@/lib/aiEstimate";
import { AiPhase, createAiActionController } from "@/lib/aiActionController";
import { AiActionState, aiActionState, aiErrorText, useAiStatus } from "@/lib/aiStatus";

export const AI_OFF_HINT = "Disponibile con l'AI accesa (Collegamenti → Chiavi dei modelli AI)";

interface Props {
  /** which AI feature this is: the key the server's estimate knows (and records in the usage ledger) */
  feature: AiFeature;
  /** the project the action works on (the estimate is computed on its data) */
  projectId: number;
  /** EXACTLY the arguments of the real call: the estimate runs the same sampling and builds the same prompts */
  params: Record<string, unknown>;
  /** model chosen for the call, when the button lets the user pick one */
  model?: string;
  /** extra sentence in the confirmation (e.g. "I temi attuali verranno sostituiti.") */
  note?: string;
  label: ReactNode;
  onRun: () => void;
  disabled?: boolean;
  variant?: "default" | "outline" | "ghost";
  size?: "sm" | "default";
  className?: string;
  /** show the muted "turn the AI on" sentence to admins when the AI is off (false = show nothing, for repeated buttons) */
  hint?: boolean;
}

type ViewProps = Omit<Props, "feature" | "projectId" | "params" | "model" | "note"> & { state: AiActionState };

/** Pure view: what the button turns into for each AI state (testable without a browser). */
export function AiActionView({ state, label, onRun, disabled, variant, size = "sm", className, hint = true }: ViewProps) {
  if (state === "hidden" || state === "loading") return null;
  if (state === "hint") return !hint ? null :  <p className="text-xs text-muted-foreground">{AI_OFF_HINT}</p>;
  return <Button type="button" size={size} variant={variant} className={className} disabled={disabled} onClick={onRun}>{label}</Button>;
}

/** Content of the confirmation: what the call will cost, before anything runs. Focus starts on «Annulla». */
export function AiConfirmView({ estimate, note, onCancel, onProceed }: {
  estimate: AiEstimate; note?: string; onCancel: () => void; onProceed: () => void;
}) {
  const warning = capWarningText(estimate);
  return (
    <div className="space-y-3 text-sm">
      <p className="font-medium">{formatEstimate(estimate)}</p>
      {estimate.model && <p className="text-xs text-muted-foreground">Modello: <span className="font-mono">{estimate.model}</span></p>}
      {note && <p>{note}</p>}
      {warning && <p role="alert" className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1 text-xs text-amber-900">{warning}</p>}
      <p className="text-xs text-muted-foreground">I token in uscita sono un massimo ipotizzato: il consumo reale può essere diverso.</p>
      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="outline" autoFocus onClick={onCancel}>Annulla</Button>
        <Button type="button" size="sm" onClick={onProceed}>Procedi</Button>
      </div>
    </div>
  );
}

/** An AI button: it exists only when the organization has turned the AI on. A click first asks the server for a cost
 *  estimate (it never runs the action); the action runs only on «Procedi». The flow lives in `createAiActionController`.
 *  If the inputs (params/model) change after the click, the estimate is discarded: what runs is what was estimated. */
export function AiAction({ feature, projectId, params, model, note, onRun, disabled, ...rest }: Props) {
  const { status } = useAiStatus();
  const [phase, setPhase] = useState<AiPhase>({ kind: "idle" });
  const latest = useRef({ feature, projectId, params, model, onRun });
  latest.current = { feature, projectId, params, model, onRun };
  const ctl = useMemo(() => createAiActionController({
    estimate: () => { const c = latest.current; return estimateAi(c.projectId, c.feature, c.params, c.model); },
    onRun: () => latest.current.onRun(),
    onChange: setPhase,
    errorText: (e) => aiErrorText(e, "Stima del costo non disponibile: l'azione non è partita."),
  }), []);
  const inputsKey = JSON.stringify([feature, projectId, params, model]);
  useEffect(() => { ctl.invalidate(); }, [ctl, inputsKey]);
  const state = aiActionState(status);
  return (
    <>
      <AiActionView state={state} onRun={ctl.click} disabled={disabled || phase.kind === "estimating"} {...rest} />
      {state === "ready" && phase.kind === "error" && <p role="alert" className="text-xs text-neg">{phase.message}</p>}
      <Dialog open={state === "ready" && phase.kind === "confirm"} onClose={ctl.cancel} role="alertdialog" title="Conferma azione AI">
        {phase.kind === "confirm" && (
          <AiConfirmView estimate={phase.estimate} note={note} onCancel={ctl.cancel} onProceed={ctl.proceed} />
        )}
      </Dialog>
    </>
  );
}

/** Wraps AI-only controls (model pickers, example questions...): they show up only when the AI is on. */
export function AiOnly({ children }: { children: ReactNode }) {
  const { status } = useAiStatus();
  return aiActionState(status) === "ready" ? <>{children}</> : null;
}

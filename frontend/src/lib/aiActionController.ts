import type { AiEstimate } from "@/api";

export type AiPhase = { kind: "idle" } | { kind: "estimating" } | { kind: "confirm"; estimate: AiEstimate } | { kind: "error"; message: string };

/** The click -> estimate -> confirm -> run flow of an AI button, with explicit transitions (no React: testable).
 *  The action runs ONLY from `proceed()` while a confirmation is open, and at most once per confirmation. */
export function createAiActionController(opts: {
  estimate: () => Promise<AiEstimate>;
  onRun: () => void;
  onChange: (p: AiPhase) => void;
  errorText?: (e: unknown) => string;
}) {
  let phase: AiPhase = { kind: "idle" };
  let token = 0; // bumped on every cancel/invalidate: a late estimate from an older click is dropped
  const set = (p: AiPhase) => { phase = p; opts.onChange(p); };
  const msg = opts.errorText ?? ((e: unknown) => (e instanceof Error ? e.message : "Stima del costo non disponibile: l'azione non è partita."));
  return {
    phase: () => phase,
    click() {
      if (phase.kind === "estimating" || phase.kind === "confirm") return;     // double click / dialog already open
      const mine = ++token;
      set({ kind: "estimating" });
      opts.estimate().then(
        (estimate) => { if (mine === token) set({ kind: "confirm", estimate }); },
        (e) => { if (mine === token) set({ kind: "error", message: msg(e) }); },
      );
    },
    /** Annulla, Esc, backdrop, X */
    cancel() { token++; if (phase.kind !== "idle") set({ kind: "idle" }); },
    proceed() {
      if (phase.kind !== "confirm") return;                                     // error / idle / already proceeded
      token++;
      set({ kind: "idle" });
      opts.onRun();
    },
    /** the inputs changed after the click: the estimate no longer describes what would run */
    invalidate() { token++; if (phase.kind !== "idle") set({ kind: "idle" }); },
  };
}

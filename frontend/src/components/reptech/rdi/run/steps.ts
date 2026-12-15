import type { RdiRun, RdiTask } from "@/api";
import { ACTIVE, TASKS, TASK_LABEL, elapsedSeconds } from "./format";

export type Step = 0 | 1 | 2 | 3;
export const STEPS = ["Dati", "Elaborazione", "Revisione", "Consegna"] as const;

/** Passo più avanzato raggiungibile: senza giro solo «Dati»; giro non finito fino a «Elaborazione». */
export function reachable(run: RdiRun | null): Step {
  if (!run) return 0;
  return run.status === "done" ? 3 : 1;
}
/** Dove si apre un giro: in corso → Elaborazione; finito → Revisione (o Consegna per i giri senza revisione). */
export function initialStep(run: RdiRun | null): Step {
  if (!run) return 0;
  if (run.status !== "done") return 1;
  return run.summary?.revisione ? 2 : 3;
}
export const canOpen = (step: Step, run: RdiRun | null) => step <= reachable(run);
/** Perché un passo è bloccato (null se si apre). */
export function lockedReason(step: Step, run: RdiRun | null): string | null {
  if (canOpen(step, run)) return null;
  return step === 1 ? "Si apre dopo l'avvio dell'elaborazione" : "Si apre a giro completato";
}
/** Passo da aprire al clic: null sul passo corrente o su un passo bloccato. */
export function stepTarget(step: Step, current: Step, run: RdiRun | null): Step | null {
  return step === current || !canOpen(step, run) ? null : step;
}
export function stepState(i: Step, current: Step, run: RdiRun | null): "current" | "done" | "todo" {
  if (i === current) return "current";
  const top = reachable(run);
  return i <= top && (i < top || run?.status === "done") ? "done" : "todo";
}

export type ActionId = "cancel-draft" | "start" | "forward" | "stop" | "to-review" | "retry" | "back" | "to-delivery" | "download-all";
/** `reason`: perché l'azione è disabilitata (solo se `disabled`), mostrato accanto al pulsante. */
export interface BarAction { id: ActionId; label: string; disabled?: boolean; reason?: string }
export interface Bar { left: BarAction | null; right: BarAction | null }

const off = (reason: string) => ({ disabled: true, reason });
const NOT_DONE = "Disponibile a giro completato";

/** Barra in basso: a sinistra l'azione secondaria, a destra quella che fa avanzare.
 *  Ogni azione disabilitata porta il motivo (`startReason` sostituisce quello generico dell'avvio). */
export function bottomBar(step: Step, run: RdiRun | null, o: { canStart: boolean; busy: boolean; startReason?: string }): Bar {
  if (step === 0) {
    return run ? { left: null, right: { id: "forward", label: "Avanti" } }
      : { left: { id: "cancel-draft", label: "Annulla" },
          right: { id: "start", label: "Avvia elaborazione",
            ...(o.busy ? off("Avvio in corso…") : !o.canStart ? off(o.startReason ?? "Carica training, test e tassonomia") : {}) } };
  }
  if (step === 1) {
    if (!run) return { left: { id: "back", label: "Indietro" }, right: { id: "to-review", label: "Vai alla revisione", ...off(NOT_DONE) } };
    if (ACTIVE.includes(run.status)) {
      return { left: { id: "stop", label: "Interrompi", ...(run.status === "cancel_requested" ? off("Interruzione già richiesta") : {}) },
               right: { id: "to-review", label: "Vai alla revisione", ...off(NOT_DONE) } };
    }
    if (run.status !== "done") return { left: { id: "back", label: "Indietro" }, right: { id: "retry", label: "Riprova", ...(o.busy ? off("Operazione in corso…") : {}) } };
    return { left: { id: "back", label: "Indietro" }, right: { id: "to-review", label: "Vai alla revisione" } };
  }
  if (step === 2) return { left: { id: "back", label: "Indietro" }, right: { id: "to-delivery", label: "Vai alla consegna" } };
  return { left: { id: "back", label: "Indietro" },
           right: { id: "download-all", label: "Scarica tutto (.zip)", ...(o.busy ? off("Download in corso…") : {}) } };
}

/** Intervalli di avanzamento usati dal runner per ciascun task. */
const RANGES: Record<RdiTask, [number, number]> = { sentiment: [0.2, 0.4], topic: [0.4, 0.6], topic_modeling: [0.6, 0.9] };
const SUMMARY_KEY = { sentiment: "sentiment", topic: "topic_analysis", topic_modeling: "topic_modeling" } as const;
export interface TaskRow { task: RdiTask; label: string; state: "todo" | "running" | "done" | "stopped"; frac: number; detail: string }

export function taskRows(run: RdiRun): TaskRow[] {
  const done = run.status === "done";
  const f = done ? 1 : run.frac;
  return TASKS.map((task, i) => {
    const [a, b] = RANGES[task];
    const state: TaskRow["state"] = done || f >= b ? "done" : f >= a ? (ACTIVE.includes(run.status) ? "running" : "stopped") : "todo";
    const n = run.live?.incerti?.[task] ?? run.summary?.revisione?.[task];
    const err = (run.summary?.[SUMMARY_KEY[task]] as { errore?: string } | undefined)?.errore;
    const parts = [state === "running" ? run.stage ?? "" : "", n !== undefined ? `${n} casi incerti` : "",
      err ? `fallito: ${err}` : ""].filter(Boolean);
    return { task, label: `Task ${i + 1} · ${TASK_LABEL[task]}`, state, frac: Math.min(1, Math.max(0, (f - a) / (b - a))), detail: parts.join(" · ") };
  });
}
/** Stima del tempo residuo in secondi (lineare sulla frazione); null finché non è attendibile. */
export function etaSeconds(run: RdiRun, now = Date.now()): number | null {
  const s = elapsedSeconds(run, now);
  if (s === null || !ACTIVE.includes(run.status) || run.frac < 0.05) return null;
  return Math.round((s / run.frac) * (1 - run.frac));
}
export function uncertainTotal(run: RdiRun): number {
  const src = run.live?.incerti && Object.keys(run.live.incerti).length ? run.live.incerti : run.summary?.revisione ?? {};
  return Object.values(src).reduce<number>((a, b) => a + (b ?? 0), 0);
}

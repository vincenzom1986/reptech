import type { RdiPreview, RdiRun, RdiTask } from "@/api";
import { type Draft, draftFiles } from "./draft";
import { ACTIVE } from "./format";
import { type ActionId, type Step, reachable } from "./steps";

/** Logica con stato dell'area di lavoro, in funzioni pure (si provano senza DOM). */

const msg = (e: unknown) => String((e as Error)?.message ?? e);
export const POLL_ACTIVE_MS = 2000;
export const POLL_ERROR_MS = 5000;

/** Prossima lettura del giro: solo finché è attivo. */
export const pollDelay = (r: RdiRun): number | null => (ACTIVE.includes(r.status) ? POLL_ACTIVE_MS : null);

export interface PollDeps<H> {
  get: (id: number) => Promise<RdiRun>; onRun: (r: RdiRun) => void; onError: (message: string) => void;
  setTimer: (fn: () => void, ms: number) => H; clearTimer: (h: H) => void;
}
/** Legge il giro subito e poi ogni 2 s finché è attivo (5 s dopo un errore). Restituisce la funzione che ferma tutto:
 *  pulisce il timer e scarta le risposte ancora in volo. Si scartano anche le risposte di un altro giro. */
export function startRunPolling<H>(runId: number, d: PollDeps<H>): () => void {
  let stopped = false;
  let timer: H | undefined;
  const schedule = (ms: number) => { timer = d.setTimer(tick, ms); };
  function tick() {
    timer = undefined;
    d.get(runId).then((r) => {
      if (stopped || r.id !== runId) return;
      d.onRun(r);
      const ms = pollDelay(r);
      if (ms !== null) schedule(ms);
    }, (e) => {
      if (stopped) return;
      d.onError(msg(e));
      schedule(POLL_ERROR_MS);
    });
  }
  tick();
  return () => {
    stopped = true;
    if (timer !== undefined) d.clearTimer(timer);
    timer = undefined;
  };
}

/** Passo verso cui porta un'azione della barra; null se l'azione non cambia passo. */
export function navTarget(action: ActionId, step: Step, run: RdiRun | null): Step | null {
  switch (action) {
    case "forward": return Math.min(reachable(run), 1) as Step;
    case "to-review": return 2;
    case "to-delivery": return 3;
    case "back": return Math.max(0, step - 1) as Step;
    default: return null;
  }
}
/** Arrivando alla Revisione da un altro passo (barra o intestazione) il fuoco va sul passo, perché le scorciatoie
 *  valgono solo dentro `[data-rdi-review]`. */
export const shouldFocusReview = (from: Step, to: Step) => to === 2 && from !== 2;

export interface ReviewTarget { task: RdiTask; post?: string }
/** «Torna alla revisione» dalla Consegna: con task (e post) apre quel caso, senza argomenti la revisione com'era. */
export function backToReview(task?: RdiTask, post?: string): { step: Step; target: ReviewTarget | null } {
  return { step: 2, target: task ? { task, ...(post !== undefined ? { post } : {}) } : null };
}
/** `key` del passo Revisione: legge `initialTask`/`initialPost` solo al montaggio, quindi cambia con task e post. */
export const reviewMountKey = (t: ReviewTarget | null) => (t ? `review:${t.task}:${t.post ?? ""}` : "review");

/** Perché «Avvia elaborazione» è bloccato oltre al caso generico (file mancanti → motivo della barra). */
export function startReasonFor(d: Draft, p: RdiPreview | null, previewBusy: boolean, previewError: string | null): string | undefined {
  if (!draftFiles(d)) return undefined;
  if (previewBusy) return "Lettura dei file in corso…";
  if (!p) return previewError ? "Lettura dei file non riuscita: usa «Rileggi»" : undefined;
  if (p.ok) return undefined;
  const n = p.errors.length;
  return n ? `L'anteprima segnala ${n === 1 ? "un errore" : `${n} errori`}: correggi i file o le colonne` : "L'anteprima non è valida";
}

/** Nome del modello linguistico del giro (configurazione congelata, poi motori), senza il prefisso del provider. */
export function llmModelName(run: RdiRun | null): string | null {
  const m = run?.config?.llm_model || run?.engines?.llm_model;
  if (!m || typeof m !== "string") return null;
  return m.split("/").pop() || null;
}

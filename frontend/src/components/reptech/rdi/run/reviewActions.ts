import type { RdiReview } from "@/api";
import { afterConfirm } from "./reviewKeys";

const msg = (e: unknown) => String((e as Error)?.message ?? e);

export type WriteOutcome =
  | { kind: "done"; review: RdiReview }
  /** Il task è cambiato nel frattempo: la risposta è vecchia e si scarta. */
  | { kind: "ignored" }
  /** Scrittura rifiutata; l'elenco è stato ricaricato comunque (null se anche la ricarica è fallita). */
  | { kind: "writeError"; message: string; review: RdiReview | null }
  /** Scrittura riuscita, ricarica fallita: la decisione è salvata ma l'elenco no. */
  | { kind: "refreshError"; message: string };

/** Conferma o ripristino: scrittura (PUT o DELETE), poi ricarica dell'elenco (vince l'ultima decisione, anche
 *  di un'altra persona). Dopo un errore di scrittura si ricarica lo stesso, per mostrare lo stato vero. */
export async function writeAndRefresh(o: { write: () => Promise<unknown>; refresh: () => Promise<RdiReview>; isCurrent: () => boolean }): Promise<WriteOutcome> {
  try {
    await o.write();
  } catch (e) {
    const review = await o.refresh().catch(() => null);
    return o.isCurrent() ? { kind: "writeError", message: msg(e), review } : { kind: "ignored" };
  }
  try {
    const review = await o.refresh();
    return o.isCurrent() ? { kind: "done", review } : { kind: "ignored" };
  } catch (e) {
    return o.isCurrent() ? { kind: "refreshError", message: msg(e) } : { kind: "ignored" };
  }
}

/** Messaggio per lo screen reader dopo una conferma. */
export function confirmAnnouncement(next: string | null): string {
  return next ? `Decisione salvata. Prossimo caso: post n. ${next}` : "Decisione salvata. Tutti i casi di questo task sono stati rivisti";
}

export interface StepPatch {
  review?: RdiReview; selected?: number; announce?: string; error?: string | null; refreshError?: string | null;
}
/** Cosa cambia nel passo dopo una scrittura. `confirmed` = caso confermato (per indice), `selectedNow` = caso aperto adesso:
 *  si avanza solo se la persona non ne ha aperto un altro nel frattempo. */
export function applyOutcome(op: "confirm" | "restore", out: WriteOutcome, o: { confirmed: number; selectedNow: number | null }): StepPatch {
  switch (out.kind) {
    case "ignored": return {};
    case "writeError": return out.review ? { error: out.message, review: out.review } : { error: out.message };
    case "refreshError": return { refreshError: `${op === "confirm" ? "Decisione salvata" : "Decisione del modello ripristinata"}, elenco non aggiornato: ${out.message}` };
    case "done": {
      if (op === "restore") return { review: out.review, refreshError: null, error: null, announce: "Ripristinata la decisione del modello" };
      const next = afterConfirm(out.review.cases, o.confirmed);
      const nextPost = next === null ? null : out.review.cases.find((c) => c.index === next)?.post_id ?? null;
      const patch: StepPatch = { review: out.review, refreshError: null, error: null, announce: confirmAnnouncement(nextPost) };
      if (o.selectedNow === o.confirmed) patch.selected = next ?? o.confirmed;
      return patch;
    }
  }
}

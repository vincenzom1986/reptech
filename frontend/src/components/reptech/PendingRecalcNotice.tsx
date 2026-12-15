import type { ReactNode } from "react";
import type { PendingRecalcReason } from "@/api";

/** Avviso «dati da ricalcolare» con i motivi dati dal server (regole del motore aggiornate, parametri
 *  modificati, elenco degli account non privati modificato, valutazioni per ente da fare). L'etichetta
 *  si mostra così come arriva. */
export function PendingRecalcNotice({ reasons, children }: { reasons: PendingRecalcReason[]; children?: ReactNode }) {
  const why = reasons.map((r) => r.label).join(", ");
  return (
    <p role="status" className="rounded-md border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">
      Dati da ricalcolare{why ? `: ${why}` : ""}. {children}
      Premi «Ricalcola» nella scheda «Arricchimento RepTech» per aggiornarli.
    </p>
  );
}

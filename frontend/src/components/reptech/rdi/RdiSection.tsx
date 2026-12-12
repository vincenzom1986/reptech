import { useEffect, useState } from "react";
import { peekNavIntent, takeNavIntent } from "@/lib/navIntent";
import { RunListPage } from "./run/RunList";
import { RunWorkspace } from "./run/RunWorkspace";

type Open = number | "new" | null;

/** Classificazione testi: elenco dei giri oppure area di lavoro di un giro (nuovo o esistente), a tutta altezza.
 *  Intento «new» (da Modelli AI › «Vai alla Prova generale»): si apre il nuovo giro al passo Dati, dove ci sono i kit
 *  di prova e la prova generale. */
export function RdiSection({ onNavigate }: { onNavigate?: (section: "ai", tab?: string) => void }) {
  // Si legge con peek (StrictMode ripete l'inizializzatore) e si consuma dopo il montaggio.
  const [open, setOpen] = useState<Open>(() => (peekNavIntent("rt-rdi") === "new" ? "new" : null));
  useEffect(() => { takeNavIntent("rt-rdi"); }, []);
  const [showRehearsal, setShowRehearsal] = useState(false);
  const show = (o: Open) => { setShowRehearsal(false); setOpen(o); };
  if (open === null) {
    return (
      <div className="min-h-0 flex-1 overflow-y-auto p-6">
        <RunListPage onOpen={show} onNew={() => show("new")} onSettings={onNavigate ? () => onNavigate("ai") : undefined}
          showRehearsal={showRehearsal} />
      </div>
    );
  }
  return <RunWorkspace key={String(open)} runId={open === "new" ? null : open} onExit={() => show(null)} onOpenRun={show}
    onRehearsalStarted={() => { setOpen(null); setShowRehearsal(true); }} />;
}

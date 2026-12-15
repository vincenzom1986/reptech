import { ReactNode, useEffect, useState } from "react";
import { UnderlineTabPanel, UnderlineTabs } from "@/design-system";
import { peekNavIntent, takeNavIntent } from "@/lib/navIntent";
import { RunListPage } from "./run/RunList";
import { RunWorkspace } from "./run/RunWorkspace";

type Open = number | "new" | null;
type Mode = "runs" | "production";
const MODES: { key: Mode; label: string }[] = [
  { key: "runs", label: "Classificazione testi" },
  { key: "production", label: "Modello in produzione" },
];

/** Classificazione testi: elenco dei giri oppure area di lavoro di un giro (nuovo o esistente), a tutta altezza.
 *  Intento «new» (da Modelli AI › «Vai alla Prova generale»): si apre il nuovo giro al passo Dati, dove ci sono i kit
 *  di prova e la prova generale. */
export function RdiSection({ onNavigate, production }: {
  onNavigate?: (section: "ai", tab?: string) => void;
  /** Valutazione del modello in produzione su un golden (RF-IA-MON-OBB-002/004): se c'è, la pagina dell'elenco
   *  diventa «Valutazione su dataset» con due schede; la prima resta Classificazione testi. */
  production?: ReactNode;
}) {
  const [mode, setMode] = useState<Mode>("runs");
  // Si legge con peek (StrictMode ripete l'inizializzatore) e si consuma dopo il montaggio.
  const [open, setOpen] = useState<Open>(() => (peekNavIntent("rt-rdi") === "new" ? "new" : null));
  useEffect(() => { takeNavIntent("rt-rdi"); }, []);
  const [showRehearsal, setShowRehearsal] = useState(false);
  const show = (o: Open) => { setShowRehearsal(false); setOpen(o); };
  if (open === null) {
    return (
      <div className="min-h-0 flex-1 overflow-y-auto p-6">
        {production !== undefined && (
          <UnderlineTabs idPrefix="valutazione" ariaLabel="Tipi di valutazione su dataset" tabs={MODES} value={mode} onChange={setMode}
            className="mb-6" />
        )}
        {production !== undefined && mode === "production" ? (
          <UnderlineTabPanel idPrefix="valutazione" value={mode}>{production}</UnderlineTabPanel>
        ) : (
          <RunListPage onOpen={show} onNew={() => show("new")} onSettings={onNavigate ? () => onNavigate("ai") : undefined}
            showRehearsal={showRehearsal} />
        )}
      </div>
    );
  }
  return <RunWorkspace key={String(open)} runId={open === "new" ? null : open} onExit={() => show(null)} onOpenRun={show}
    onRehearsalStarted={() => { setOpen(null); setShowRehearsal(true); }} />;
}

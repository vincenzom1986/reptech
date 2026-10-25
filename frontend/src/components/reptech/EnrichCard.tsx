import { useCallback, useEffect, useRef, useState } from "react";
import { RefreshCw } from "lucide-react";
import { EnrichStatus, getReptechEnrichStatus, startReptechEnrich } from "@/api";
import { useAuthContext } from "@/auth";
import { Button } from "@/components/ui/button";
import { stoppedText } from "@/lib/aiStatus";
import { exclusionSummary } from "@/lib/reptechFormat";
import { Panel } from "./widgets";

const STAGE: Record<string, string> = {
  queued: "in coda", entities: "riconoscimento enti", exclusions: "esclusione contenuti non rilevanti",
  classification: "sentiment e topic", topics: "topic del Dizionario Tematico",
  interlocutions: "interlocuzioni e risposte", done: "completato",
  retention: "cancellazione dei dati (conservazione)",
};

/** Stato dell'arricchimento RepTech (parte da solo dopo import e caricamento dizionari). */
export function EnrichCard({ projectId, reloadKey = 0, onDone }: { projectId: number; reloadKey?: number; onDone?: () => void }) {
  const { me } = useAuthContext();
  const supervisor = me?.user.role === "admin" || me?.user.role === "owner";
  const [st, setSt] = useState<EnrichStatus | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const prev = useRef<string | undefined>(undefined);

  const refresh = useCallback(() => {
    getReptechEnrichStatus(projectId).then(setSt).catch(() => setSt(null));
  }, [projectId]);
  useEffect(refresh, [refresh, reloadKey]);
  useEffect(() => {
    if (st?.status === "running" && !timer.current) timer.current = setInterval(refresh, 2000);
    if (st?.status !== "running" && timer.current) { clearInterval(timer.current); timer.current = null; }
    if (prev.current === "running" && st?.status === "done") onDone?.();
    prev.current = st?.status;
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh, onDone]);

  return (
    <Panel title="Arricchimento RepTech" hint="Riconoscimento degli enti, sentiment a 5 classi, topic del Dizionario Tematico, interlocuzioni con prima risposta dell'ente e reiterazioni. Parte da solo dopo ogni import e caricamento dei dizionari.">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        {!st || st.status === "idle" ? <span className="text-muted-foreground">Nessuna elaborazione ancora eseguita.</span>
          : st.status === "running" ? <span>In corso: {STAGE[st.stage ?? ""] ?? st.stage} {st.total ? `(${st.done ?? 0}/${st.total})` : ""}</span>
          : st.status === "error" ? <span className="text-destructive">Errore: {st.error}</span>
          : st.status === "stopped" ? <span className="text-amber-800">{stoppedText(st.stop_reason)}</span>
          : <span className="text-pos">Completato · {st.classified ? `${st.classified} contenuti classificati` : "nessun contenuto nuovo da classificare"}{st.failed ? ` · ${st.failed} da ritentare` : ""}</span>}
        {supervisor && (
          <Button size="sm" variant="outline" className="h-8 gap-1" disabled={st?.status === "running"}
            onClick={() => startReptechEnrich(projectId).then(refresh).catch(() => refresh())}>
            <RefreshCw className="h-3.5 w-3.5" /> Ricalcola
          </Button>
        )}
      </div>
      {st?.status === "done" && exclusionSummary(st.excluded) && (
        <p className="mt-2 text-xs text-muted-foreground">{exclusionSummary(st.excluded)} (fuori dal dataset di interesse, non classificati).</p>
      )}
      {st?.warning && <p className="mt-2 text-sm text-amber-800">{st.warning}</p>}
    </Panel>
  );
}

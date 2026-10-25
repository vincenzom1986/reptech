import { useCallback, useEffect, useRef, useState } from "react";
import { getAgeRefineStatus, startAgeRefine, AgeRefineStatus } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { Button } from "@/components/ui/button";
import { aiErrorText, stoppedText } from "@/lib/aiStatus";
import { EnrichShell } from "@/components/EnrichShell";
import { formatInt } from "@/lib/formatNumber";

export function AgeRefineCard({ projectId, reloadKey = 0, bare = false }: { projectId: number; reloadKey?: number; bare?: boolean }) {
  const [st, setSt] = useState<AgeRefineStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const refresh = useCallback(() => {
    getAgeRefineStatus(projectId).then((s) => { setSt(s); setErr(null); }).catch(() => setErr("Stato non disponibile"));
  }, [projectId]);
  useEffect(() => { refresh(); }, [refresh, reloadKey]);
  useEffect(() => {
    if (st?.status === "running" && !timer.current) timer.current = setInterval(refresh, 2000);
    if (st?.status !== "running" && timer.current) { clearInterval(timer.current); timer.current = null; }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);
  const start = async () => {
    setErr(null);
    try { await startAgeRefine(projectId); refresh(); }
    catch (e) { setErr(aiErrorText(e, "Avvio non riuscito (attività già in corso o chiave AI mancante)")); }
  };
  if (!st) return err ? (
    <EnrichShell title="Affina età (AI)" bare={bare}>
      <div className="text-neg">{err}</div>
      <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button>
    </EnrichShell>
  ) : null;
  const done = st.done + st.failed;
  const pct = st.total > 0 ? Math.round((done / st.total) * 100) : 0;
  return (
    <EnrichShell title="Affina età (AI)" bare={bare}>
      {st.status === "running" ? (
        <>
          <div>Affinamento AI… {done}/{st.total} autori</div>
          <div className="h-2 w-full rounded bg-muted"><div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} /></div>
        </>
      ) : (
        <>
          {st.status === "stopped" && <div className="text-amber-800">{stoppedText(st.stop_reason)} · {st.done} autori affinati</div>}
          {st.status === "error" && <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>}
          <div className="text-muted-foreground">
            {st.remaining > 0
              ? `${formatInt(st.remaining)} autori affinabili con AI`
              : "Nessun autore da affinare"}
          </div>
          {st.remaining > 0 && (
            <AiAction feature="age_refine" projectId={projectId} params={{}} onRun={start} label="Affina età con AI (top 200)" />
          )}
          <div className="text-xs text-muted-foreground">Affina i più influenti con l'AI (ha un costo). Il resto resta stima euristica.</div>
        </>
      )}
      {err && <div className="text-neg">{err}</div>}
    </EnrichShell>
  );
}

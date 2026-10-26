import { useCallback, useEffect, useRef, useState } from "react";
import { getAgeStatus, startAgeEstimate, AgeStatus } from "@/api";
import { Button } from "@/components/ui/button";
import { EnrichShell } from "@/components/EnrichShell";
import { formatInt } from "@/lib/formatNumber";

export const AGE_RESULT_WHERE = "Dove vedo il risultato? Conversazioni → Promoter e detractor → Chi parla";

export function AgeEstimateCard({ projectId, reloadKey = 0, bare = false }: { projectId: number; reloadKey?: number; bare?: boolean }) {
  const [st, setSt] = useState<AgeStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(() => {
    getAgeStatus(projectId).then((s) => { setSt(s); setErr(null); })
      .catch(() => setErr("Stato non disponibile"));
  }, [projectId]);

  useEffect(() => { refresh(); }, [refresh, reloadKey]);
  useEffect(() => {
    if (st?.status === "running" && !timer.current) timer.current = setInterval(refresh, 2000);
    if (st?.status !== "running" && timer.current) { clearInterval(timer.current); timer.current = null; }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);

  const start = async () => {
    setErr(null);
    try { await startAgeEstimate(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (job già in corso)"); }
  };

  if (!st) return err ? (
    <EnrichShell title="Stima età (cluster)" bare={bare}>
      <div className="text-neg">{err}</div>
      <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button>
    </EnrichShell>
  ) : null;

  const pct = st.total > 0 ? Math.round((st.done / st.total) * 100) : 0;
  return (
    <EnrichShell title="Stima età (cluster)" bare={bare}>
      {st.status === "running" ? (
        <>
          <div>Stima in corso… {st.done}/{st.total} autori</div>
          <div className="h-2 w-full rounded bg-muted"><div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} /></div>
        </>
      ) : (
        <>
          {st.status === "error" && <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>}
          <div className="text-muted-foreground">
            {st.remaining > 0
              ? `${formatInt(st.remaining)} autori social senza stima età`
              : "Stima età calcolata per gli autori social"}
          </div>
          {st.remaining > 0 && (
            <Button size="sm" onClick={start}>Stima età autori ({formatInt(st.remaining)})</Button>
          )}
          <div className="text-xs text-muted-foreground">Stima statistica di cluster (canale + linguaggio), non un dato certo del singolo.</div>
          <div className="text-xs text-muted-foreground">{AGE_RESULT_WHERE}</div>
        </>
      )}
      {err && <div className="text-neg">{err}</div>}
    </EnrichShell>
  );
}

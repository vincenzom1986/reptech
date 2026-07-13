import { useCallback, useEffect, useRef, useState } from "react";
import { getAgeStatus, startAgeEstimate, AgeStatus } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function AgeEstimateCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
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
    <Card><CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Stima età (cluster)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm"><div className="text-neg">{err}</div>
        <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button></CardContent></Card>
  ) : null;

  const pct = st.total > 0 ? Math.round((st.done / st.total) * 100) : 0;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Stima età (cluster)</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">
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
                ? `${st.remaining.toLocaleString("it-IT")} autori social senza stima età`
                : "Stima età calcolata per gli autori social"}
            </div>
            {st.remaining > 0 && (
              <Button size="sm" onClick={start}>Stima età autori ({st.remaining.toLocaleString("it-IT")})</Button>
            )}
            <div className="text-xs text-muted-foreground">Stima statistica di cluster (canale + linguaggio), non un dato certo del singolo.</div>
          </>
        )}
        {err && <div className="text-neg">{err}</div>}
      </CardContent>
    </Card>
  );
}

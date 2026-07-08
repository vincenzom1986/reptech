import { useCallback, useEffect, useRef, useState } from "react";
import { getSentimentEnrichStatus, startSentimentEnrich, SentimentEnrichStatus } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";

export function SentimentEnrichCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [st, setSt] = useState<SentimentEnrichStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = useCallback(() => {
    getSentimentEnrichStatus(projectId)
      .then((s) => { setSt(s); setErr(null); })
      .catch(() => setErr("Stato non disponibile"));
  }, [projectId]);

  useEffect(() => { refresh(); }, [refresh, reloadKey]);

  useEffect(() => {
    if (st?.status === "running" && !timer.current) {
      timer.current = setInterval(refresh, 2000);
    }
    if (st?.status !== "running" && timer.current) {
      clearInterval(timer.current); timer.current = null;
    }
    return () => { if (timer.current) { clearInterval(timer.current); timer.current = null; } };
  }, [st?.status, refresh]);

  const start = async () => {
    setErr(null);
    try { await startSentimentEnrich(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (job già in corso o chiave LLM mancante)"); }
  };

  if (!st) {
    if (!err) return null;
    return (
      <Card>
        <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment AI</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm">
          <div className="text-neg">{err}</div>
          <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button>
        </CardContent>
      </Card>
    );
  }
  const pct = st.total > 0 ? Math.round(((st.done + st.failed) / st.total) * 100) : 0;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-sm font-medium">Sentiment AI</CardTitle></CardHeader>
      <CardContent className="space-y-2 text-sm">
        {st.status === "running" ? (
          <>
            <div>Calcolo in corso… {st.done + st.failed}/{st.total}</div>
            <div className="h-2 w-full rounded bg-muted">
              <div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} />
            </div>
          </>
        ) : (
          <>
            {st.status === "error" && (
              <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>
            )}
            <div className="text-muted-foreground">
              {st.remaining > 0
                ? `${st.remaining.toLocaleString("it-IT")} post senza sentiment`
                : "Tutti i post hanno un sentiment"}
              {st.status === "done" && ` · ultimo giro: ${st.done} calcolati${st.failed ? `, ${st.failed} falliti` : ""}`}
            </div>
            {st.remaining > 0 && (
              <Button size="sm" onClick={start}>
                Calcola sentiment mancante ({st.remaining.toLocaleString("it-IT")})
              </Button>
            )}
          </>
        )}
        {err && <div className="text-neg">{err}</div>}
      </CardContent>
    </Card>
  );
}

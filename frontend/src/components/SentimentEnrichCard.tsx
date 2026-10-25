import { useCallback, useEffect, useRef, useState } from "react";
import { getSentimentEnrichStatus, startSentimentEnrich, SentimentEnrichStatus } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { Button } from "@/components/ui/button";
import { aiErrorText, stoppedText } from "@/lib/aiStatus";
import { EnrichShell } from "@/components/EnrichShell";
import { formatInt } from "@/lib/formatNumber";

export function SentimentEnrichCard({ projectId, reloadKey = 0, bare = false }: { projectId: number; reloadKey?: number; bare?: boolean }) {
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
    catch (e) { setErr(aiErrorText(e, "Avvio non riuscito (attività già in corso o chiave AI mancante)")); }
  };

  if (!st) {
    if (!err) return null;
    return (
      <EnrichShell title="Sentiment AI" bare={bare}>
        <div className="text-neg">{err}</div>
        <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button>
      </EnrichShell>
    );
  }
  const pct = st.total > 0 ? Math.round(((st.done + st.failed) / st.total) * 100) : 0;
  return (
    <EnrichShell title="Sentiment AI" bare={bare}>
      {st.status === "running" ? (
        <>
          <div>Calcolo in corso… {st.done + st.failed}/{st.total}</div>
          <div className="h-2 w-full rounded bg-muted">
            <div className="h-2 rounded bg-primary" style={{ width: `${pct}%` }} />
          </div>
        </>
      ) : (
        <>
          {st.status === "stopped" && <div className="text-amber-800">{stoppedText(st.stop_reason)} · {st.done} calcolati, il resto resta da fare</div>}
          {st.status === "error" && (
            <div className="text-neg">Ultimo tentativo non riuscito — puoi riprovare.</div>
          )}
          <div className="text-muted-foreground">
            {st.remaining > 0
              ? `${formatInt(st.remaining)} post senza sentiment`
              : "Tutti i post hanno un sentiment"}
            {st.status === "done" && ` · ultimo giro: ${st.done} calcolati${st.failed ? `, ${st.failed} falliti` : ""}`}
          </div>
          {st.remaining > 0 && (
            <AiAction feature="sentiment" projectId={projectId} params={{}} onRun={start} label={`Calcola sentiment mancante (${formatInt(st.remaining)})`} />
          )}
        </>
      )}
      {err && <div className="text-neg">{err}</div>}
    </EnrichShell>
  );
}

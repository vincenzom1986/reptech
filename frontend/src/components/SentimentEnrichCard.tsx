import { useCallback, useEffect, useRef, useState } from "react";
import { getSentimentEnrichStatus, startSentimentEnrich, startSentimentRules, startSentimentStudent, SentimentEnrichStatus } from "@/api";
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

  const startStudent = async () => {
    setErr(null);
    try { await startSentimentStudent(projectId); refresh(); }
    catch (e) { setErr(aiErrorText(e, "Avvio non riuscito (attività già in corso o chiave AI mancante)")); }
  };
  const startRules = async () => {
    setErr(null);
    try { await startSentimentRules(projectId); refresh(); }
    catch { setErr("Avvio non riuscito (attività già in corso)"); }
  };

  if (!st) {
    if (!err) return null;
    return (
      <EnrichShell title="Sentiment" bare={bare}>
        <div className="text-neg">{err}</div>
        <Button size="sm" variant="outline" onClick={refresh}>Riprova</Button>
      </EnrichShell>
    );
  }
  const pct = st.total > 0 ? Math.round(((st.done + st.failed) / st.total) * 100) : 0;
  return (
    <EnrichShell title="Sentiment" bare={bare}>
      {st.status === "running" ? (
        <>
          <div>{runningText(st)} {st.done + st.failed}/{st.total}</div>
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
            {(st.rules_count ?? 0) > 0 && ` · ${formatInt(st.rules_count ?? 0)} con il voto di base (dizionario)`}
            {st.status === "done" && ` · ultimo giro: ${st.done} calcolati${st.failed ? `, ${st.failed} falliti` : ""}`}
          </div>
          {st.mode === "student" && st.report && <div className="text-muted-foreground">{reportText(st.report)}</div>}
          {(st.remaining > 0 || (st.rules_count ?? 0) > 0) && (
            <div className="flex flex-wrap items-center gap-2">
              {st.remaining > 0 && <Button size="sm" variant="outline" onClick={startRules}>Calcola voto di base (gratis)</Button>}
              <AiAction feature="sentiment" projectId={projectId} params={{}} onRun={start} label={`Calcola sentiment con AI (${formatInt(st.remaining + (st.rules_count ?? 0))})`} />
            </div>
          )}
          {(st.remaining > 0 || (st.rules_count ?? 0) > 0) && (
            <div className="space-y-1">
              <AiAction feature="sentiment_student" projectId={projectId} params={{}} onRun={startStudent} label="Migliora con AI (maestro e allievo)" />
              <div className="text-xs text-muted-foreground">
                Il voto di base conta le parole buone e cattive (un testo senza parole note vale neutro): è gratuito ma grossolano. Con «maestro e allievo» l’AI
                vota solo circa 400 post e un piccolo modello locale impara da lei e vota gli altri.
              </div>
            </div>
          )}
        </>
      )}
      {err && <div className="text-neg">{err}</div>}
    </EnrichShell>
  );
}

function runningText(st: SentimentEnrichStatus): string {
  if (st.mode === "rules") return "Calcolo del voto di base…";
  if (st.mode === "student") {
    if (st.phase === "teacher") return "L’AI vota gli esempi…";
    if (st.phase === "training") return "L’allievo sta imparando…";
    return "L’allievo vota i post…";
  }
  return "Calcolo in corso…";
}

function reportText(r: NonNullable<SentimentEnrichStatus["report"]>): string {
  const pct = (x: number | null) => (x == null ? "—" : `${Math.round(x * 100)}%`);
  if (r.ok) {
    return `L’allievo ha imparato da ${r.taught} voti dell’AI. Su esempi mai visti azzecca il ${pct(r.accuracy)} (rispondere sempre allo stesso modo darebbe ${pct(r.baseline)}).`;
  }
  if (r.reason === "non_migliora") {
    return `L’allievo non ha superato la prova (${pct(r.accuracy)} contro ${pct(r.baseline)} di chi risponde sempre uguale): non ha votato nessun post. I ${r.taught} voti dell’AI restano salvati.`;
  }
  return "Troppi pochi esempi per addestrare l’allievo: i voti dell’AI restano salvati.";
}

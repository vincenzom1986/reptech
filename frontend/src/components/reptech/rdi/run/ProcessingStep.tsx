import { useEffect, useRef } from "react";
import type { RdiLlmStats, RdiRun } from "@/api";
import { Card, CardContent, CardHeader, InlineMessage, StatusBadge, typography, type StatusVariant } from "@/design-system";
import { elapsedSeconds, mmss, num } from "./format";
import { type TaskRow, etaSeconds, taskRows, uncertainTotal } from "./steps";

const ROW_STATE: Record<TaskRow["state"], [StatusVariant, string]> = {
  todo: ["neutral", "In attesa"], running: ["info", "In corso"], done: ["success", "Completato"], stopped: ["danger", "Fermo"],
};

/** Indicatore con etichetta, valore grande e nota (riusato dalla Consegna). */
export function Indicator({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className={typography.label}>{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      <div className={typography.caption}>{hint}</div>
    </CardContent></Card>
  );
}

function TaskLine({ r, llm }: { r: TaskRow; llm: RdiLlmStats | null | undefined }) {
  const [variant, text] = ROW_STATE[r.state];
  const p = Math.round(r.frac * 100);
  const running = r.state === "running";
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{r.label}</span>
        <span className="flex items-center gap-2">
          {running && llm && <span className={typography.caption}>{`${llm.chiamate} chiamate · ${llm.errori} errori`}</span>}
          {running && <span className="text-sm tabular-nums">{`${p}%`}</span>}
          <StatusBadge variant={variant} dot={running}>{text}</StatusBadge>
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded bg-muted" role="progressbar" aria-label={r.label}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={p}>
        <div className="h-full bg-primary transition-all" style={{ width: `${Math.max(2, p)}%` }} />
      </div>
      {r.detail && <p className={typography.caption}>{r.detail}</p>}
    </div>
  );
}

/** Registro: una voce per riga (lo screen reader annuncia solo le righe nuove), sempre in fondo. */
function RunLog({ lines }: { lines: string[] }) {
  const ref = useRef<HTMLOListElement>(null);
  useEffect(() => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [lines.length]);
  return (
    <ol ref={ref} role="log" aria-live="polite" tabIndex={0} aria-label="Registro elaborazione"
      className="max-h-[60vh] space-y-0.5 overflow-y-auto whitespace-pre-wrap font-mono text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      {lines.length ? lines.map((l, i) => <li key={i}>{l}</li>) : <li>—</li>}
    </ol>
  );
}

function timeHint(run: RdiRun, eta: number | null): string {
  if (run.status === "cancel_requested") return "Interruzione richiesta…";
  if (run.status === "failed" || run.status === "cancelled") return "giro fermo";
  if (run.status === "done") return "completato";
  return eta !== null ? `stima residua ~${mmss(eta)}` : "stima non ancora disponibile";
}

/** Passo 2: avanzamento per task, indicatori (tempo, LLM, casi incerti) e registro. */
export function ProcessingView({ run, now = Date.now() }: { run: RdiRun; now?: number }) {
  const secs = elapsedSeconds(run, now);
  const eta = etaSeconds(run, now);
  const llm = run.live?.llm;
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-6">
        {run.status === "failed" && <InlineMessage tone="error">{`Il giro non è andato a buon fine: ${run.error ?? "errore sconosciuto"}`}</InlineMessage>}
        {run.status === "cancelled" && <InlineMessage tone="info">Giro interrotto: «Riprova» lo rilancia con gli stessi file e la stessa configurazione.</InlineMessage>}
        {run.status === "queued" && <InlineMessage tone="info">In attesa del worker ML…</InlineMessage>}
        <div className="grid gap-3 sm:grid-cols-3">
          <Indicator label="Tempo trascorso" value={secs === null ? "—" : mmss(secs)}
            hint={timeHint(run, eta)} />
          <Indicator label="Chiamate LLM" value={llm ? String(llm.chiamate) : "—"}
            hint={llm ? `${llm.errori} errori · ${num(llm.secondi_medi)} s in media` : "LLM non usato o non ancora chiamato"} />
          <Indicator label="Casi incerti finora" value={String(uncertainTotal(run))} hint="trovati finora, da rivedere al passo 3" />
        </div>
        <Card>
          <CardHeader title="Task" description="Fase corrente, avanzamento e dettaglio" />
          <CardContent className="space-y-4 py-4">{taskRows(run).map((r) => <TaskLine key={r.task} r={r} llm={llm} />)}</CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader title="Registro" />
        <CardContent className="py-4">
          <RunLog lines={run.log ?? []} />
        </CardContent>
      </Card>
    </div>
  );
}

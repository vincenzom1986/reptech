import type { RdiRun } from "@/api";
import { Card, CardContent, CardHeader, InlineMessage, StatusBadge, typography, type StatusVariant } from "@/design-system";
import { elapsedSeconds, mmss, num } from "./format";
import { type TaskRow, etaSeconds, taskRows, uncertainTotal } from "./steps";

const ROW_STATE: Record<TaskRow["state"], [StatusVariant, string]> = {
  todo: ["neutral", "In attesa"], running: ["info", "In corso"], done: ["success", "Fatto"], stopped: ["danger", "Fermo"],
};

function Indicator({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className={typography.label}>{label}</div>
      <div className="text-2xl font-semibold tabular-nums">{value}</div>
      <div className={typography.caption}>{hint}</div>
    </CardContent></Card>
  );
}

function TaskLine({ r }: { r: TaskRow }) {
  const [variant, text] = ROW_STATE[r.state];
  const p = Math.round(r.frac * 100);
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{r.label}</span>
        <StatusBadge variant={variant} dot={r.state === "running"}>{text}</StatusBadge>
      </div>
      <div className="h-2 w-full overflow-hidden rounded bg-muted" role="progressbar" aria-label={r.label}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={p}>
        <div className="h-full bg-primary transition-all" style={{ width: `${Math.max(2, p)}%` }} />
      </div>
      {r.detail && <p className={typography.caption}>{r.detail}</p>}
    </div>
  );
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
            hint={eta !== null ? `stima residua ~${mmss(eta)}` : run.status === "done" ? "completato" : "stima non ancora disponibile"} />
          <Indicator label="Chiamate LLM" value={llm ? String(llm.chiamate) : "—"}
            hint={llm ? `${llm.errori} errori · ${num(llm.secondi_medi)} s in media` : "LLM non usato o non ancora chiamato"} />
          <Indicator label="Casi incerti" value={String(uncertainTotal(run))} hint="trovati finora, da rivedere al passo 3" />
        </div>
        <Card>
          <CardHeader title="Task" description="Fase corrente, avanzamento e dettaglio" />
          <CardContent className="space-y-4 py-4">{taskRows(run).map((r) => <TaskLine key={r.task} r={r} />)}</CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader title="Registro" />
        <CardContent className="py-4">
          <pre aria-live="polite" className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap text-xs">{(run.log ?? []).join("\n") || "—"}</pre>
        </CardContent>
      </Card>
    </div>
  );
}

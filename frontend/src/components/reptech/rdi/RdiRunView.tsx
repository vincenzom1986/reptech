import { useEffect, useState } from "react";
import { CheckCircle2, Download, FileText, Square, Trash2, XCircle } from "lucide-react";
import { RdiRun, RdiRunStatus, cancelRdiRun, deleteRdiRun, downloadRdi, getRdiRun, listRdiRuns } from "@/api";
import { Button } from "@/components/ui/button";
import { saveBlob } from "@/lib/reptechFormat";
import { Panel } from "../widgets";

export const STATUS_LABEL: Record<RdiRunStatus, string> = {
  queued: "In coda", running: "In esecuzione", cancel_requested: "Annullamento…", done: "Completato",
  failed: "Fallito", cancelled: "Annullato",
};
const ACTIVE: RdiRunStatus[] = ["queued", "running", "cancel_requested"];
export const DELIVERABLES = ["predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv"];

function fmtTime(s: string | null) {
  return s ? new Date(s).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "medium" }) : "—";
}
export function elapsed(r: RdiRun): string {
  if (!r.started_at) return "";
  const end = r.finished_at ? new Date(r.finished_at).getTime() : Date.now();
  const s = Math.max(0, Math.round((end - new Date(r.started_at).getTime()) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}
const num = (v?: number) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 2 }));

async function save(id: number, file?: string) {
  const { blob, name } = await downloadRdi(id, file);
  saveBlob(blob, name);
}

function Box({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="rounded-md border p-3"><div className="mb-1 text-xs font-medium text-muted-foreground">{title}</div>{children}</div>;
}

/** Un giro: avanzamento dal vivo, poi esito, controlli §7 e file da consegnare. */
export function RdiRunView({ runId, onDeleted }: { runId: number; onDeleted?: () => void }) {
  const [run, setRun] = useState<RdiRun | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [showLog, setShowLog] = useState(false);
  const [, setTick] = useState(0);

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => getRdiRun(runId).then((r) => {
      if (stop) return;
      setRun(r); setErr(null);
      if (ACTIVE.includes(r.status)) timer = setTimeout(load, 2000);
    }).catch((e) => { if (!stop) { setErr(String(e.message ?? e)); timer = setTimeout(load, 5000); } });
    load();
    const clock = setInterval(() => setTick((t) => t + 1), 1000);       // tempo trascorso
    return () => { stop = true; clearTimeout(timer); clearInterval(clock); };
  }, [runId]);

  if (!run) return <p className="text-sm text-muted-foreground">{err ? `Errore: ${err}` : "Caricamento…"}</p>;
  const active = ACTIVE.includes(run.status);
  const s = run.summary;
  const act = (p: Promise<unknown>) => p.catch((e) => setErr(String(e.message ?? e)));

  return (
    <Panel title={`Giro n. ${run.id}${run.label ? ` — ${run.label}` : ""}`}
      action={<span className="text-xs text-muted-foreground">{STATUS_LABEL[run.status]} · {elapsed(run)}</span>}>
      <div className="space-y-4 text-sm">
        <p className="text-xs text-muted-foreground">
          Training <b>{run.files.train}</b> · test <b>{run.files.test}</b> · tassonomia <b>{run.files.taxonomy}</b> · avviato {fmtTime(run.created_at)}
          {run.requested_by ? ` da ${run.requested_by}` : ""} · motori: sentiment {run.engines.sentiment_engine}, topic {run.engines.topic_engine}
          {run.engines.llm_model ? `, LLM ${run.engines.llm_model}` : ", senza LLM"}
        </p>

        {active && (
          <div className="space-y-1">
            <div className="h-2 w-full overflow-hidden rounded bg-muted" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(run.frac * 100)}>
              <div className="h-full bg-primary transition-all" style={{ width: `${Math.max(3, run.frac * 100)}%` }} />
            </div>
            <div className="flex items-center justify-between gap-2">
              <span aria-live="polite">{run.status === "queued" ? "In attesa del worker ML…" : run.stage}</span>
              <Button size="sm" variant="outline" className="h-7 gap-1" disabled={run.status === "cancel_requested"}
                onClick={() => act(cancelRdiRun(run.id).then(setRun))}><Square className="h-3.5 w-3.5" /> Annulla</Button>
            </div>
          </div>
        )}

        {run.error && <p className={run.status === "done" ? "text-amber-800" : "text-destructive"} role="alert">{run.error}</p>}
        {err && <p className="text-destructive" role="alert">Errore: {err}</p>}

        {s && (
          <>
            <div className="grid gap-2 md:grid-cols-3">
              <Box title="Task 1 — sentiment">
                <div>{s.sentiment.motore ?? "—"}</div>
                <div className="text-xs text-muted-foreground">punti stimati in validazione: {num(s.sentiment.punti_cv)}/10</div>
                {s.sentiment.errore && <div className="text-xs text-destructive">{s.sentiment.errore}</div>}
              </Box>
              <Box title="Task 2 — topic analysis">
                <div>{s.topic_analysis.motore ?? "—"}</div>
                <div className="text-xs text-muted-foreground">punti stimati: {num(s.topic_analysis.punti_cv)}/10 · topic medi per post {num(s.topic_analysis.topic_medi_test)} · post senza topic {num(s.topic_analysis.test_senza_topic)}</div>
                {s.topic_analysis.errore && <div className="text-xs text-destructive">{s.topic_analysis.errore}</div>}
              </Box>
              <Box title="Task 3 — topic modeling">
                <div>{s.topic_modeling.metodo ?? "—"}</div>
                <div className="text-xs text-muted-foreground">{num(s.topic_modeling.numero_topic)} topic · {num(s.topic_modeling.outlier)} outlier · punti stimati {num(s.topic_modeling.punti_stimati)}/10</div>
                {s.topic_modeling.errore && <div className="text-xs text-destructive">{s.topic_modeling.errore}</div>}
              </Box>
            </div>
            {s.golden && (
              <Box title={`Punteggio sul golden${run.files.golden ? ` (${run.files.golden})` : ""} — solo prove interne`}>
                {s.golden.errore ? <div className="text-xs text-destructive">{s.golden.errore}</div> : (
                  <>
                    <div>Sentiment <b>{num(s.golden.sentiment_punti)}/10</b> · topic analysis <b>{num(s.golden.topic_punti)}/10</b>
                      <span className="text-xs text-muted-foreground"> (Unclassified Rate letterale: {num(s.golden.topic_punti_ur_letterale)}/10)</span></div>
                    <div className="text-xs text-muted-foreground">
                      {num(s.golden.post_confrontati)} post confrontati · macro-F1 {num(s.golden.sentiment?.macro_f1)}% · negativi P {num(s.golden.sentiment?.neg_precision)}% R {num(s.golden.sentiment?.neg_recall)}%
                      {" "}· Misclassification Rate {num(s.golden.topic?.misclassification_rate)}% · Unclassified Rate {num(s.golden.topic?.unclassified_rate)}%
                    </div>
                  </>
                )}
              </Box>
            )}
            <div>
              <h4 className="mb-1 font-medium">Controlli dei file di consegna (§7)</h4>
              <ul className="space-y-1">
                {s.validazione.map((v) => (
                  <li key={v.file} className="flex items-start gap-2">
                    {v.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600" aria-label="superato" />
                      : <XCircle className="mt-0.5 h-4 w-4 text-destructive" aria-label="non superato" />}
                    <span><b>{v.file}</b>{v.errori.length > 0 && <span className="text-destructive"> — {v.errori.join("; ")}</span>}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-1 text-xs text-muted-foreground">Durata {num(s.secondi)} s · {s.dati.train} righe di training, {s.dati.test} di test.</p>
            </div>
          </>
        )}

        {run.status === "done" && (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" className="h-8 gap-1" onClick={() => act(save(run.id))}><Download className="h-3.5 w-3.5" /> Scarica tutto (zip)</Button>
            {DELIVERABLES.map((f) => (
              <Button key={f} size="sm" variant="outline" className="h-8 gap-1" onClick={() => act(save(run.id, f))}><Download className="h-3.5 w-3.5" /> {f}</Button>
            ))}
            <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => act(save(run.id, "metodologia.pdf"))}><FileText className="h-3.5 w-3.5" /> Metodologia (PDF)</Button>
            <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => act(save(run.id, "metodologia.md"))}><FileText className="h-3.5 w-3.5" /> Metodologia (testo)</Button>
            <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => act(save(run.id, "report.json"))}><FileText className="h-3.5 w-3.5" /> Report tecnico</Button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3">
          {(run.log?.length ?? 0) > 0 && (
            <button type="button" className="text-xs underline text-muted-foreground" onClick={() => setShowLog((x) => !x)}>
              {showLog ? "Nascondi" : "Mostra"} il registro ({run.log!.length} passi)
            </button>
          )}
          {!active && onDeleted && (
            <button type="button" className="inline-flex items-center gap-1 text-xs text-destructive underline"
              onClick={() => { if (confirm("Eliminare il giro con i file caricati e i risultati?")) act(deleteRdiRun(run.id).then(onDeleted)); }}>
              <Trash2 className="h-3 w-3" /> Elimina giro e file
            </button>
          )}
        </div>
        {showLog && <pre className="max-h-72 overflow-auto rounded bg-muted p-2 text-xs">{run.log!.join("\n")}</pre>}
      </div>
    </Panel>
  );
}

/** Elenco dei giri dell'organizzazione. */
export function RdiRuns({ onOpen, reloadKey }: { onOpen: (id: number) => void; reloadKey?: number }) {
  const [runs, setRuns] = useState<RdiRun[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => listRdiRuns().then((r) => {
      if (stop) return;
      setRuns(r);
      if (r.some((x) => ACTIVE.includes(x.status))) timer = setTimeout(load, 3000);
    }).catch((e) => setErr(String(e.message ?? e)));
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [reloadKey]);
  if (err) return <p className="text-sm text-destructive">Errore: {err}</p>;
  if (!runs) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  if (!runs.length) return <p className="text-sm text-muted-foreground">Nessun giro ancora: avviane uno da «Nuova valutazione».</p>;
  return (
    <Panel title="Giri eseguiti">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted-foreground">
          <tr><th className="py-1 font-medium">N.</th><th className="font-medium">Etichetta</th><th className="font-medium">Avviato</th>
            <th className="font-medium">Stato</th><th className="font-medium">Durata</th><th className="font-medium">Consegna §7</th><th /></tr>
        </thead>
        <tbody className="divide-y">
          {runs.map((r) => (
            <tr key={r.id}>
              <td className="py-1 tabular-nums">{r.id}</td>
              <td>{r.label ?? <span className="text-muted-foreground">{r.files.test}</span>}</td>
              <td className="tabular-nums">{fmtTime(r.created_at)}</td>
              <td>{STATUS_LABEL[r.status]}{ACTIVE.includes(r.status) && r.status !== "queued" ? ` (${Math.round(r.frac * 100)}%)` : ""}</td>
              <td className="tabular-nums">{elapsed(r)}</td>
              <td>{r.summary ? (r.summary.validazione.every((v) => v.ok) ? "valida" : "da correggere") : "—"}</td>
              <td className="text-right"><Button size="sm" variant="outline" className="h-7" onClick={() => onOpen(r.id)}>Apri</Button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

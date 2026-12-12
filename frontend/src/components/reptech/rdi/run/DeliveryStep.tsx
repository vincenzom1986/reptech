import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import type { RdiCorrectionRow, RdiCounts, RdiDelivery, RdiTask, RdiVersion } from "@/api";
import { downloadRdi, getRdiDelivery, listRdiCorrections } from "@/api";
import { Button, Card, CardContent, CardHeader, DataTable, ErrorBlock, InlineMessage, StatusBadge, TableSkeleton, typography,
  type DataTableColumn } from "@/design-system";
import { saveBlob } from "@/lib/reptechFormat";
import { cn } from "@/lib/utils";
import { Indicator } from "./Indicator";
import { DELIVERABLES, METHOD_PDF, TASKS, TASK_LABEL, fmtTime, num } from "./format";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const VERSION_LABEL: Record<RdiVersion, string> = { corrected: "Con correzioni", model: "Solo modello" };
const VERSION_NOTE: Record<RdiVersion, string> = {
  corrected: "I file includono le decisioni della revisione; gli output dei modelli restano conservati.",
  model: "Output dei modelli senza interventi: la metodologia lo dichiara.",
};
const FILES = [...DELIVERABLES, METHOD_PDF];

export function deliveryKpis(counts: RdiCounts) {
  return TASKS.map((t) => ({ task: t, label: TASK_LABEL[t], value: String(counts[t].corrected),
    hint: `corretti su ${counts[t].reviewed} rivisti · ${counts[t].cases} casi incerti` }));
}
/** Pulsante di un file: disattivato (con il motivo) se il giro non lo ha o se lo si sta scaricando. */
export function fileState(d: RdiDelivery, file: string, downloading: ReadonlySet<string>): { disabled: boolean; reason: string | null } {
  if (!d.files.includes(file)) return { disabled: true, reason: "Non presente in questo giro" };
  if (downloading.has(file)) return { disabled: true, reason: "Download in corso…" };
  return { disabled: false, reason: null };
}

export function VersionToggle({ version, onChange }: { version: RdiVersion; onChange: (v: RdiVersion) => void }) {
  return (
    <div className="flex items-center gap-2">
      <span id="rdi-version-label" className={typography.label}>Versione</span>
      <div role="group" aria-labelledby="rdi-version-label" className="inline-flex gap-1">
        {(["corrected", "model"] as RdiVersion[]).map((v) => (
          <Button key={v} size="sm" variant={v === version ? "default" : "outline"} aria-pressed={v === version} onClick={() => onChange(v)}>
            {VERSION_LABEL[v]}
          </Button>
        ))}
      </div>
    </div>
  );
}

export interface DeliveryViewProps {
  delivery: RdiDelivery | null; corrections: RdiCorrectionRow[]; version: RdiVersion; onVersion: (v: RdiVersion) => void;
  onDownload: (file: string) => void;
  /** Senza argomenti torna alla revisione; con task e post apre quel caso. */
  onBackToReview: (task?: RdiTask, postId?: string) => void;
  loadError: string | null; onRetry: () => void;
  /** File in download (i loro pulsanti restano disattivati) ed errore dell'ultimo download. */
  downloading: ReadonlySet<string>; downloadError: string | null;
  /** Si stanno caricando i dati della versione appena scelta: si mostrano quelli precedenti. */
  updating: boolean;
}

type Row = { r: RdiCorrectionRow; i: number };

/** Passo 4, solo presentazione: quanto è stato rivisto e corretto, registro, controlli §7 e file della versione scelta.
 *  Lo zip completo è nella barra in basso. */
export function DeliveryView({ delivery: d, corrections, version, onVersion, onDownload, onBackToReview, loadError, onRetry,
  downloading, downloadError, updating }: DeliveryViewProps) {
  if (loadError) return <ErrorBlock message={loadError} onRetry={onRetry} />;
  if (!d) return <TableSkeleton rows={6} label="Preparazione della consegna" />;
  const cols: DataTableColumn<Row>[] = [
    { key: "post", header: "Post", cell: ({ r }) => (
      <Button size="sm" variant="link" className="h-auto p-0" title={r.text} onClick={() => onBackToReview(r.task, r.post_id)}>
        {r.post_id}<span className="sr-only"> — apri nella revisione</span>
      </Button>) },
    { key: "task", header: "Task", cell: ({ r }) => TASK_LABEL[r.task] },
    { key: "model", header: "Modello", cell: ({ r }) => r.model_label },
    { key: "value", header: "Correzione", cell: ({ r }) => <strong>{r.value_label}</strong> },
    { key: "note", header: "Motivazione", cell: ({ r }) => r.note || "—" },
    { key: "user", header: "Autore", cell: ({ r }) => r.decided_by || "—" },
    { key: "at", header: "Ora", cell: ({ r }) => fmtTime(r.created_at) },
  ];
  const g = d.golden;
  // Contenuto dai dati caricati (durante un cambio di versione sono ancora quelli della precedente); la scelta da `version`.
  const shown = d.version;
  const showLog = d.available && shown === "corrected";
  return (
    <div aria-busy={updating} className="space-y-4">
      {updating && <p role="status" className={typography.caption}>Aggiornamento…</p>}
      {downloadError && <InlineMessage tone="error">{downloadError}</InlineMessage>}
      {!d.available && <InlineMessage tone="info">{`${d.message ?? ""} Si consegnano i file originali del giro.`.trim()}</InlineMessage>}
      {d.available && (
        <div className="grid gap-4 sm:grid-cols-3">
          {deliveryKpis(d.counts).map((k) => <Indicator key={k.task} label={k.label} value={k.value} hint={k.hint} />)}
        </div>
      )}
      <div className={cn("grid gap-4", showLog && "lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]")}>
        {showLog && (
          <Card>
            <CardHeader title="Registro delle correzioni" description="Entra nella documentazione metodologica."
              actions={<Button size="sm" variant="ghost" onClick={() => onBackToReview()}>Torna alla revisione</Button>} />
            <CardContent className="px-0 py-2">
              {corrections.length
                ? <DataTable columns={cols} rows={corrections.map((r, i) => ({ r, i }))} rowKey={({ r, i }) => `${i}-${r.task}-${r.post_id}`}
                    caption="Registro delle correzioni" />
                : <p className={cn(typography.caption, "px-5 py-3")}>Nessuna correzione: i casi rivisti sono stati confermati, oppure non ce ne sono.</p>}
            </CardContent>
          </Card>
        )}
        <Card>
          <CardHeader title="Controlli di formato (§7)" description={!d.available ? "Sui file originali del giro" : `Sulla versione ${shown === "model" ? "solo modello" : "con correzioni"}`} />
          <CardContent className="space-y-2">
            {d.validation.length === 0 && <p className={typography.caption}>Controlli non disponibili per questo giro</p>}
            <ul className="space-y-2">
              {d.validation.map((v) => (
                <li key={v.file} className="flex items-start gap-2 text-sm">
                  <StatusBadge variant={v.ok ? "success" : "danger"}>{v.ok ? "OK" : "Errori"}</StatusBadge>
                  <div className="min-w-0">
                    <div className="font-medium">{v.file}</div>
                    {v.errori.length > 0 && <p className="text-xs text-neg">{v.errori.slice(0, 5).join("; ")}{v.errori.length > 5 ? ` e altri ${v.errori.length - 5}` : ""}</p>}
                  </div>
                </li>
              ))}
            </ul>
            {g && (g.errore ? <p className={typography.caption}>{g.errore}</p>
              : <p className="text-sm">{`Punteggio sul golden: sentiment ${num(g.sentiment_punti)}/10 · topic ${num(g.topic_punti)}/10`}</p>)}
          </CardContent>
        </Card>
      </div>
      <Card>
        <CardHeader title="File da consegnare" description={d.available ? VERSION_NOTE[shown] : "File originali del giro"}
          actions={d.available ? <VersionToggle version={version} onChange={onVersion} /> : undefined} />
        <CardContent className="space-y-2">
          <div className="flex flex-wrap gap-x-4 gap-y-2">
            {FILES.map((f, i) => {
              const s = fileState(d, f, downloading);
              const rid = s.reason ? `rdi-file-reason-${i}` : undefined;
              return (
                <div key={f} className="flex items-center gap-2">
                  <Button variant="outline" disabled={s.disabled} aria-describedby={rid} onClick={() => onDownload(f)}><Download aria-hidden="true" />{f}</Button>
                  {rid && <span id={rid} className={typography.caption}>{s.reason}</span>}
                </div>
              );
            })}
          </div>
          <p className={typography.caption}>Lo zip con tutti i file è nella barra in basso.</p>
        </CardContent>
      </Card>
    </div>
  );
}

/** Passo 4: carica controlli e registro della versione scelta (si ricaricano al cambio di versione) e scarica i singoli file.
 *  La versione la tiene chi monta il passo, perché serve anche a «Scarica tutto (.zip)» della barra. */
export function DeliveryStep({ runId, version, onVersion, onBackToReview }: {
  runId: number; version: RdiVersion; onVersion: (v: RdiVersion) => void; onBackToReview: (task?: RdiTask, postId?: string) => void;
}) {
  const [d, setD] = useState<RdiDelivery | null>(null);
  const [rows, setRows] = useState<RdiCorrectionRow[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<ReadonlySet<string>>(new Set());
  const [updating, setUpdating] = useState(false);
  const [dlErr, setDlErr] = useState<string | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let stop = false;
    // Al cambio di versione la vista resta montata con i dati precedenti (la scelta della versione non perde il fuoco).
    setUpdating(true); setErr(null);
    Promise.all([getRdiDelivery(runId, version), listRdiCorrections(runId)])
      .then(([x, r]) => { if (!stop) { setD(x); setRows(r); } })
      .catch((e) => { if (!stop) setErr(msg(e)); })
      .finally(() => { if (!stop) setUpdating(false); });
    return () => { stop = true; };
  }, [runId, version, reload]);
  const download = (file: string) => {
    setDlErr(null); setDownloading((s) => new Set(s).add(file));
    downloadRdi(runId, file, version).then(({ blob, name }) => saveBlob(blob, name))
      .catch((e) => setDlErr(`Download di ${file} non riuscito: ${msg(e)}`))
      .finally(() => setDownloading((s) => { const n = new Set(s); n.delete(file); return n; }));
  };
  return (
    <DeliveryView delivery={d} corrections={rows} version={version} onVersion={onVersion} onDownload={download}
      onBackToReview={onBackToReview} loadError={err} onRetry={() => setReload((x) => x + 1)} downloading={downloading} downloadError={dlErr} updating={updating && d !== null} />
  );
}

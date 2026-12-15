import { useEffect, useRef, useState } from "react";
import { Plus } from "lucide-react";
import type { RdiRun } from "@/api";
import { deleteRdiRun, listRdiRuns, retryRdiRun } from "@/api";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, DataTable, EmptyState, ErrorBlock, InlineMessage, PageHeader, StatusBadge,
  TableSkeleton, typography, type DataTableColumn } from "@/design-system";
import { RdiRehearsal } from "../RdiRehearsal";
import { RdiReadiness } from "./Readiness";
import { ACTIVE, STATUS_LABEL, STATUS_VARIANT, fmtTime } from "./format";

const msg = (e: unknown) => String((e as Error)?.message ?? e);
const pts = (v?: number) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 1 }));
const DELETE_LOCKED = "Interrompi il giro prima di eliminarlo";

export function goldenText(r: RdiRun): string {
  const g = r.summary?.golden;
  if (!g) return "—";
  return g.errore ? "golden non utilizzabile" : `S ${pts(g.sentiment_punti)} · T ${pts(g.topic_punti)}`;
}
const uncertain = (r: RdiRun) => {
  const v = r.summary?.revisione;
  return v ? `${Object.values(v).reduce<number>((a, b) => a + (b ?? 0), 0)} casi incerti` : "—";
};

export function RunTable({ runs, onOpen, onDelete, onRetry, retrying = null }: {
  runs: RdiRun[]; onOpen: (id: number) => void; onDelete: (r: RdiRun) => void; onRetry: (r: RdiRun) => void;
  /** Giro per cui «Riprova» è in corso: il pulsante non riparte (niente secondo giro da un doppio clic). */
  retrying?: number | null;
}) {
  const cols: DataTableColumn<RdiRun>[] = [
    { key: "name", header: "Giro", cell: (r) => (
      <button type="button" className="text-left font-medium hover:underline" onClick={() => onOpen(r.id)}>
        {r.label || `Giro n. ${r.id}`}<span className={`block ${typography.caption}`}>{fmtTime(r.created_at)}</span>
      </button>) },
    { key: "status", header: "Stato", cell: (r) => <StatusBadge variant={STATUS_VARIANT[r.status]} dot={ACTIVE.includes(r.status)}>{STATUS_LABEL[r.status]}</StatusBadge> },
    { key: "files", header: "File", cell: (r) => `${r.files.train} · ${r.files.test}` },
    { key: "review", header: "Revisione", cell: uncertain },
    { key: "golden", header: "Golden", cell: goldenText },
    { key: "act", header: "Azioni", align: "right", cell: (r) => {
      // Un giro che il worker sta usando non si elimina: il pulsante resta raggiungibile e dice perché.
      const locked = r.status === "running" || r.status === "cancel_requested";
      const reasonId = locked ? `rdi-del-reason-${r.id}` : undefined;
      return (
        <div className="flex items-center justify-end gap-1">
          {(r.status === "failed" || r.status === "cancelled") && (
            <Button size="sm" variant="outline" aria-disabled={retrying !== null || undefined}
              className={retrying !== null ? "cursor-not-allowed opacity-50" : undefined}
              onClick={() => { if (retrying === null) onRetry(r); }}>{retrying === r.id ? "Avvio…" : "Riprova"}</Button>)}
          <Button size="sm" variant="outline" onClick={() => onOpen(r.id)}>Apri</Button>
          <Button size="sm" variant="ghost" aria-disabled={locked || undefined} aria-describedby={reasonId} title={locked ? DELETE_LOCKED : undefined}
            className={locked ? "cursor-not-allowed opacity-50" : undefined} onClick={() => { if (!locked) onDelete(r); }}>Elimina</Button>
          {reasonId && <span id={reasonId} className="sr-only">{DELETE_LOCKED}</span>}
        </div>
      );
    } },
  ];
  return <DataTable columns={cols} rows={runs} rowKey={(r) => String(r.id)} caption="Giri di classificazione" />;
}

/** Pagina d'arrivo: semafori, elenco dei giri, «Nuovo giro», prova generale e scaletta del giorno.
 *  `showRehearsal`: si arriva qui dopo aver avviato la prova generale, che si apre già. */
export function RunListPage({ onOpen, onNew, onSettings, showRehearsal }: {
  onOpen: (id: number) => void; onNew: () => void; onSettings?: () => void; showRehearsal?: boolean;
}) {
  const [runs, setRuns] = useState<RdiRun[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<RdiRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [actErr, setActErr] = useState<string | null>(null);
  const [retryErr, setRetryErr] = useState<string | null>(null);
  const [retrying, setRetrying] = useState<number | null>(null);
  const retryLock = useRef(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = () => listRdiRuns().then((r) => {
      if (stop) return;
      setRuns(r); setErr(null);
      if (r.some((x) => ACTIVE.includes(x.status))) timer = setTimeout(load, 5000);
    }).catch((e) => { if (!stop) setErr(msg(e)); });
    load();
    return () => { stop = true; clearTimeout(timer); };
  }, [reload]);
  const del = () => {
    if (!toDelete) return;
    setBusy(true); setActErr(null);
    deleteRdiRun(toDelete.id).then(() => { setToDelete(null); setReload((x) => x + 1); })
      .catch((e) => setActErr(msg(e))).finally(() => setBusy(false));
  };
  const retry = (r: RdiRun) => {
    if (retryLock.current) return;          // il ref ferma anche due clic nello stesso render
    retryLock.current = true;
    setRetrying(r.id); setRetryErr(null);
    retryRdiRun(r.id).then((n) => onOpen(n.id)).catch((e) => setRetryErr(`«Riprova» non riuscito: ${msg(e)}`))
      .finally(() => { retryLock.current = false; setRetrying(null); });
  };
  return (
    <div className="space-y-6">
      <PageHeader title="Classificazione testi"
        subtitle="Training etichettato, test e tassonomia: sentiment, topic e topic modeling, poi revisione dei casi incerti e consegna."
        actions={<>
          {onSettings && <Button variant="outline" onClick={onSettings}>Modelli AI</Button>}
          <Button onClick={onNew}><Plus aria-hidden="true" /> Nuovo giro</Button>
        </>} />
      <RdiReadiness reloadKey={reload} />
      <Card>
        <CardHeader title="Giri" description="I file della Banca restano nel sistema finché non elimini il giro" />
        <CardContent className="space-y-2 px-0 py-2">
          {retryErr && <InlineMessage tone="error" className="px-5">{retryErr}</InlineMessage>}
          {err ? <ErrorBlock message={err} onRetry={() => setReload((x) => x + 1)} />
            : !runs ? <TableSkeleton rows={4} label="Caricamento dei giri" />
            : !runs.length ? <EmptyState title="Nessun giro" description="Carica training, test e tassonomia per il primo giro." action={<Button onClick={onNew}>Nuovo giro</Button>} />
            : <RunTable runs={runs} onOpen={onOpen} onDelete={setToDelete} onRetry={retry} retrying={retrying} />}
        </CardContent>
      </Card>
      <details open={showRehearsal || undefined} className="rounded-md border bg-card px-5 py-3">
        <summary className="cursor-pointer text-sm font-medium">Prova generale e scaletta del giorno</summary>
        <div className="mt-3"><RdiRehearsal onOpen={onOpen} /></div>
      </details>
      <ConfirmDialog open={!!toDelete} title="Eliminare il giro?" confirmLabel="Elimina" danger busy={busy} error={actErr}
        onConfirm={del} onCancel={() => { setToDelete(null); setActErr(null); }}>
        File caricati, risultati e correzioni vengono cancellati.
      </ConfirmDialog>
    </div>
  );
}

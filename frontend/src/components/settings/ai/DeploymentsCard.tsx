import { useState } from "react";
import { Pencil, PlugZap, Plus, Trash2 } from "lucide-react";
import type { AiDeployment } from "@/api";
import { Button, Card, CardHeader, ConfirmDialog, DataTable, EmptyState, StatusBadge, Tooltip } from "@/design-system";
import type { DeploymentChecks } from "./aiHelpers";
import { DeploymentDrawer } from "./DeploymentDrawer";

export const GLOBAL_WARNING = "i dati possono essere elaborati fuori dall'UE: non usarlo con il materiale della Banca";

export function ResidencyBadge({ residency }: { residency: AiDeployment["residency"] }) {
  if (residency === "eu") return <StatusBadge variant="success">Data Zone UE</StatusBadge>;
  return (
    <Tooltip content={`Global: ${GLOBAL_WARNING}`}>
      <button type="button" className="rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label={`Global: ${GLOBAL_WARNING}`}>
        <StatusBadge variant="warning">Global</StatusBadge>
      </button>
    </Tooltip>
  );
}

export function CheckBadge({ check }: { check?: DeploymentChecks[string] }) {
  if (!check) return <span className="text-xs text-muted-foreground">Non provato</span>;
  if (check.running) return <StatusBadge variant="neutral">Prova in corso…</StatusBadge>;
  return check.ok ? <StatusBadge variant="success" dot>Raggiungibile</StatusBadge>
    : <span className="space-y-0.5"><StatusBadge variant="danger" dot>Errore</StatusBadge>
      {check.error && <span className="block max-w-xs break-words text-xs text-neg">{check.error}</span>}</span>;
}

/** Deployment dichiarati (lista + modifica in pannello laterale). Ogni modifica salva l'elenco intero. */
export function DeploymentsCard({ deployments, checks, onTest, onSave }: {
  deployments: AiDeployment[]; checks: DeploymentChecks;
  onTest: (d: AiDeployment) => void; onSave: (list: AiDeployment[]) => Promise<void>;
}) {
  const [editing, setEditing] = useState<AiDeployment | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [removing, setRemoving] = useState<AiDeployment | null>(null);
  const [removeErr, setRemoveErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const openNew = () => { setEditing(null); setDrawer(true); };
  const submit = (d: AiDeployment) => onSave(editing
    ? deployments.map((x) => (x.name === editing.name ? d : x))
    : [...deployments, d]);
  const confirmRemove = async () => {
    if (!removing) return;
    setBusy(true); setRemoveErr(null);
    try { await onSave(deployments.filter((x) => x.name !== removing.name)); setRemoving(null); }
    catch (e) { setRemoveErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };

  return (
    <Card>
      <CardHeader title="Deployment" description="Deployment della risorsa Foundry usati come azure/<nome>, con la residenza dei dati dichiarata."
        actions={<Button size="sm" className="h-8 gap-1" onClick={openNew}><Plus className="h-3.5 w-3.5" /> Aggiungi</Button>} />
      {deployments.length === 0 ? (
        <EmptyState title="Nessun deployment dichiarato"
          description="Senza dichiarazione un deployment è considerato «residenza non dichiarata» e non si può usare con dati reali." />
      ) : (
        <DataTable caption="Deployment dichiarati" rows={deployments} rowKey={(d) => d.name} columns={[
          { key: "name", header: "Nome", cell: (d) => <span className="font-medium">{d.name}</span> },
          { key: "kind", header: "Tipo", cell: (d) => (d.kind === "llm" ? "LLM" : "Embedding") },
          { key: "res", header: "Residenza dati", cell: (d) => <ResidencyBadge residency={d.residency} /> },
          { key: "lat", header: "Latenza", align: "right", cell: (d) => {
            const c = checks[d.name];
            return <span className="tabular-nums">{c?.latency_ms !== undefined && !c.running ? `${c.latency_ms} ms` : "—"}</span>;
          } },
          { key: "state", header: "Stato", cell: (d) => <CheckBadge check={checks[d.name]} /> },
          { key: "act", header: "Azioni", align: "right", cell: (d) => (
            <div className="flex justify-end gap-1">
              <Button size="sm" variant="outline" className="h-7 gap-1" disabled={checks[d.name]?.running} onClick={() => onTest(d)}
                aria-label={`Prova ${d.name}`}><PlugZap className="h-3.5 w-3.5" /> Prova</Button>
              <Button size="sm" variant="ghost" className="h-7" onClick={() => { setEditing(d); setDrawer(true); }}
                aria-label={`Modifica ${d.name}`}><Pencil className="h-3.5 w-3.5" /></Button>
              <Button size="sm" variant="ghost" className="h-7" onClick={() => { setRemoving(d); setRemoveErr(null); }}
                aria-label={`Elimina ${d.name}`}><Trash2 className="h-3.5 w-3.5" /></Button>
            </div>
          ) },
        ]} />
      )}
      <DeploymentDrawer open={drawer} initial={editing} existingNames={deployments.map((d) => d.name)}
        onClose={() => setDrawer(false)} onSubmit={submit} />
      <ConfirmDialog open={!!removing} title="Eliminare il deployment?" confirmLabel="Elimina" danger busy={busy} error={removeErr}
        onConfirm={confirmRemove} onCancel={() => setRemoving(null)}>
        <p>«{removing?.name}» non sarà più dichiarato: i giri con dati reali che lo usano verranno bloccati.</p>
      </ConfirmDialog>
    </Card>
  );
}

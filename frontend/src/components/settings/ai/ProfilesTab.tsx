import { useState } from "react";
import { Copy, Pencil, Play, Plus, Trash2 } from "lucide-react";
import type { AiProfile, RdiValues } from "@/api";
import { Button, Card, CardHeader, ConfirmDialog, DataTable, EmptyState, InlineMessage, StatusBadge } from "@/design-system";
import { copyName, formatWhen, profileSummary } from "./aiHelpers";
import { ProfileDraft, ProfileDrawer } from "./ProfileDrawer";

export interface ProfilesTabProps {
  profiles: AiProfile[];
  active: string | null;
  activeModified: boolean;
  current: RdiValues;
  onSave: (d: ProfileDraft, originalName?: string) => Promise<void>;
  onActivate: (name: string) => Promise<void>;
  onDelete: (name: string) => Promise<void>;
}

type Confirm = { kind: "activate" | "delete"; profile: AiProfile } | null;

export function ProfileStatus({ isActive, modified }: { isActive: boolean; modified: boolean }) {
  if (!isActive) return <span className="text-xs text-muted-foreground">—</span>;
  return modified ? <StatusBadge variant="warning" dot>Attivo · modificato</StatusBadge> : <StatusBadge variant="info" dot>Attivo</StatusBadge>;
}

/** Profili: configurazioni complete con nome. Attivare un profilo sostituisce le impostazioni correnti. */
export function ProfilesTab({ profiles, active, activeModified, current, onSave, onActivate, onDelete }: ProfilesTabProps) {
  const [drawer, setDrawer] = useState<{ profile: AiProfile | null } | null>(null);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const isActive = (p: AiProfile) => !!active && p.name.toLowerCase() === active.toLowerCase();
  const names = profiles.map((p) => p.name);

  const doConfirm = async () => {
    if (!confirm) return;
    setBusy(true); setErr(null);
    try {
      if (confirm.kind === "activate") { await onActivate(confirm.profile.name); setMsg({ ok: true, text: `Profilo «${confirm.profile.name}» attivato` }); }
      else { await onDelete(confirm.profile.name); setMsg({ ok: true, text: `Profilo «${confirm.profile.name}» eliminato` }); }
      setConfirm(null);
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  const duplicate = async (p: AiProfile) => {
    setMsg(null);
    const name = copyName(p.name, names);
    try { await onSave({ name, description: p.description, values: p.values }); setMsg({ ok: true, text: `Creato «${name}»` }); }
    catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
  };

  return (
    <Card>
      <CardHeader title="Profili" description="Configurazioni pronte da attivare: l'attivazione sostituisce Modelli e Motori RDI correnti."
        actions={<Button size="sm" className="h-8 gap-1" onClick={() => setDrawer({ profile: null })}>
          <Plus className="h-3.5 w-3.5" /> Salva impostazioni correnti come profilo</Button>} />
      {msg && <InlineMessage tone={msg.ok ? "success" : "error"} className="px-5 pt-3">{msg.text}</InlineMessage>}
      {profiles.length === 0 ? <EmptyState title="Nessun profilo" description="Salva le impostazioni correnti per crearne uno." /> : (
        <DataTable caption="Profili di configurazione" rows={profiles} rowKey={(p) => p.name} columns={[
          { key: "name", header: "Nome", cell: (p) => <span className="font-medium">{p.name}</span> },
          { key: "desc", header: "Descrizione", className: "max-w-xs text-muted-foreground", cell: (p) => p.description || "—" },
          { key: "sum", header: "Riepilogo", className: "max-w-xs text-xs", cell: (p) => profileSummary(p.values) },
          { key: "state", header: "Stato", cell: (p) => <ProfileStatus isActive={isActive(p)} modified={activeModified} /> },
          { key: "upd", header: "Aggiornato", className: "whitespace-nowrap text-xs text-muted-foreground",
            cell: (p) => <>{formatWhen(p.updated_at)}{p.updated_by && <span className="block">{p.updated_by}</span>}</> },
          { key: "act", header: "Azioni", align: "right", cell: (p) => (
            <div className="flex justify-end gap-1">
              <Button size="sm" variant="outline" className="h-7 gap-1" disabled={isActive(p) && !activeModified}
                onClick={() => { setErr(null); setConfirm({ kind: "activate", profile: p }); }} aria-label={`Attiva ${p.name}`}>
                <Play className="h-3.5 w-3.5" /> Attiva</Button>
              <Button size="sm" variant="ghost" className="h-7" onClick={() => setDrawer({ profile: p })} aria-label={`Modifica ${p.name}`}>
                <Pencil className="h-3.5 w-3.5" /></Button>
              <Button size="sm" variant="ghost" className="h-7" onClick={() => duplicate(p)} aria-label={`Duplica ${p.name}`}>
                <Copy className="h-3.5 w-3.5" /></Button>
              <Button size="sm" variant="ghost" className="h-7" disabled={isActive(p)} title={isActive(p) ? "Il profilo attivo non si può eliminare" : undefined}
                onClick={() => { setErr(null); setConfirm({ kind: "delete", profile: p }); }} aria-label={`Elimina ${p.name}`}>
                <Trash2 className="h-3.5 w-3.5" /></Button>
            </div>
          ) },
        ]} />
      )}
      <ProfileDrawer open={!!drawer} profile={drawer?.profile ?? null} current={current} existingNames={names}
        onClose={() => setDrawer(null)} onSubmit={async (d, orig) => { await onSave(d, orig); setMsg({ ok: true, text: `Profilo «${d.name}» salvato` }); }} />
      <ConfirmDialog open={confirm?.kind === "activate"} title={`Attivare «${confirm?.profile.name ?? ""}»?`} confirmLabel="Attiva"
        busy={busy} error={err} onConfirm={doConfirm} onCancel={() => setConfirm(null)}>
        <p>Le impostazioni del profilo <strong>sostituiscono</strong> quelle correnti di Modelli e Motori RDI; i valori che il profilo non indica tornano ai predefiniti.</p>
        <p>I giri già in coda o in corso non cambiano: usano la configurazione con cui sono stati avviati.</p>
      </ConfirmDialog>
      <ConfirmDialog open={confirm?.kind === "delete"} title={`Eliminare «${confirm?.profile.name ?? ""}»?`} confirmLabel="Elimina" danger
        busy={busy} error={err} onConfirm={doConfirm} onCancel={() => setConfirm(null)}>
        <p>Il profilo viene eliminato definitivamente. Le impostazioni correnti non cambiano.</p>
      </ConfirmDialog>
    </Card>
  );
}

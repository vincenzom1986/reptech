import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { AiProfile, RdiValues } from "@/api";
import { Button, Drawer, FormField, InlineMessage, TextInput, typography } from "@/design-system";
import { profileSummary } from "./aiHelpers";

export interface ProfileDraft { name: string; description: string; values: RdiValues }

/** Nuovo profilo (dalle impostazioni correnti) o modifica di uno esistente: nome, descrizione e,
 *  su richiesta, valori aggiornati con le impostazioni correnti. */
export function ProfileDrawer({ open, profile, current, existingNames, onClose, onSubmit }: {
  open: boolean; profile: AiProfile | null; current: RdiValues; existingNames: string[];
  onClose: () => void; onSubmit: (d: ProfileDraft, originalName?: string) => Promise<void>;
}) {
  const [d, setD] = useState<ProfileDraft>({ name: "", description: "", values: current });
  const [replaced, setReplaced] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    setD(profile ? { name: profile.name, description: profile.description ?? "", values: profile.values } : { name: "", description: "", values: current });
    setReplaced(false); setErr(null);
  }, [open, profile, current]);

  const name = d.name.trim();
  const dup = !!name && existingNames.some((n) => n.toLowerCase() === name.toLowerCase() && n.toLowerCase() !== profile?.name.toLowerCase());
  const submit = async () => {
    setBusy(true); setErr(null);
    try { await onSubmit({ ...d, name }, profile?.name); onClose(); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <Drawer open={open} onClose={onClose} title={profile ? `Modifica profilo` : "Salva impostazioni correnti come profilo"}
      description={profile ? "Rinomina il profilo, cambia la descrizione o aggiorna i suoi valori." : "Il profilo conserva tutte le impostazioni correnti di Modelli e Motori RDI."}
      footer={<>
        <Button size="sm" variant="outline" onClick={onClose} disabled={busy}>Annulla</Button>
        <Button size="sm" onClick={submit} disabled={busy || !name || dup || name.length > 80}>{busy ? "Salvataggio…" : "Salva profilo"}</Button>
      </>}>
      <FormField id="prof-name" label="Nome" required error={dup ? "Esiste già un profilo con questo nome" : name.length > 80 ? "Al massimo 80 caratteri" : null}>
        <TextInput value={d.name} maxLength={90} autoComplete="off" onChange={(e) => setD({ ...d, name: e.target.value })} />
      </FormField>
      <FormField id="prof-desc" label="Descrizione" helper="Quando usarlo (al massimo 300 caratteri).">
        <textarea className="min-h-20 w-full rounded-md border border-input bg-background px-2 py-1.5 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          maxLength={300} value={d.description} onChange={(e) => setD({ ...d, description: e.target.value })} />
      </FormField>
      <div className="space-y-2 rounded-md border border-border bg-muted/40 px-3 py-2">
        <p className={typography.label}>Valori del profilo</p>
        <p className="text-sm">{profileSummary(d.values)}</p>
        {profile && (
          <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => { setD({ ...d, values: current }); setReplaced(true); }}>
            <RefreshCw className="h-3.5 w-3.5" /> Aggiorna con le impostazioni correnti</Button>
        )}
        {replaced && <InlineMessage tone="info" className="text-xs">Valori sostituiti con le impostazioni correnti: si salvano con «Salva profilo».</InlineMessage>}
      </div>
      {err && <InlineMessage tone="error">{err}</InlineMessage>}
    </Drawer>
  );
}

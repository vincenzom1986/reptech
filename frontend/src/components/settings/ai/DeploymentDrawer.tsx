import { useEffect, useState } from "react";
import type { AiDeployment, AiKind, AiResidency } from "@/api";
import { Button, Drawer, FormField, InlineMessage, NativeSelect, TextInput } from "@/design-system";

const EMPTY: AiDeployment = { name: "", kind: "llm", residency: "eu" };

/** Aggiunta o modifica di un deployment dichiarato. `onSubmit` salva l'intero elenco sul server: un 422
 *  ritorna come errore e resta visibile nel pannello. */
export function DeploymentDrawer({ open, initial, existingNames, onClose, onSubmit }: {
  open: boolean; initial: AiDeployment | null; existingNames: string[];
  onClose: () => void; onSubmit: (d: AiDeployment) => Promise<void>;
}) {
  const [d, setD] = useState<AiDeployment>(initial ?? EMPTY);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) { setD(initial ?? EMPTY); setErr(null); } }, [open, initial]);

  const name = d.name.trim();
  const dup = !!name && existingNames.some((n) => n.toLowerCase() === name.toLowerCase() && n.toLowerCase() !== initial?.name.toLowerCase());
  const nameErr = dup ? "Esiste già un deployment con questo nome" : null;
  const submit = async () => {
    setBusy(true); setErr(null);
    try { await onSubmit({ ...d, name }); onClose(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <Drawer open={open} onClose={onClose} title={initial ? "Modifica deployment" : "Aggiungi deployment"}
      description="Il nome è quello del deployment nella risorsa Azure AI Foundry (si usa come azure/<nome>). La residenza la dichiara chi ha creato il deployment."
      footer={<>
        <Button size="sm" variant="outline" onClick={onClose} disabled={busy}>Annulla</Button>
        <Button size="sm" onClick={submit} disabled={busy || !name || dup}>{busy ? "Salvataggio…" : "Salva"}</Button>
      </>}>
      <FormField id="dep-name" label="Nome del deployment" required error={nameErr} helper="es. gpt-6-sol oppure text-embedding-3-large">
        <TextInput value={d.name} autoComplete="off" onChange={(e) => setD({ ...d, name: e.target.value })} />
      </FormField>
      <FormField id="dep-kind" label="Tipo">
        <NativeSelect value={d.kind} onChange={(e) => setD({ ...d, kind: e.target.value as AiKind })}>
          <option value="llm">LLM</option>
          <option value="embedding">Embedding</option>
        </NativeSelect>
      </FormField>
      <FormField id="dep-res" label="Residenza dei dati"
        helper={d.residency === "global" ? "Global: i dati possono essere elaborati fuori dall'UE. Non usarlo con il materiale della Banca." : "Data Zone UE: i dati restano nell'Unione europea."}>
        <NativeSelect value={d.residency} onChange={(e) => setD({ ...d, residency: e.target.value as AiResidency })}>
          <option value="eu">Data Zone UE</option>
          <option value="global">Global</option>
        </NativeSelect>
      </FormField>
      {err && <InlineMessage tone="error">{err}</InlineMessage>}
    </Drawer>
  );
}

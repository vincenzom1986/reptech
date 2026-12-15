import { useState } from "react";
import { LlmKeyStatus, deleteLlmKey, setLlmKey, testLlmKey } from "@/api";
import { Button, FormField, InlineMessage, StatusBadge, TextInput } from "@/design-system";
import { formatWhen } from "./ai/aiHelpers";

/** Chiave API di un provider: stato, inserimento/sostituzione, prova, rimozione (solo se salvata in-app). */
export function ProviderKeyRow({ status, onChanged, title }: { status: LlmKeyStatus; onChanged: () => void; title?: string }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [test, setTest] = useState<{ ok: boolean; error?: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function act(fn: () => Promise<void>) {
    setBusy(true); setErr(null);
    try { await fn(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }
  const save = () => act(async () => { if (!value.trim()) return; await setLlmKey(status.provider, value.trim()); setValue(""); setTest(null); onChanged(); });
  const remove = () => act(async () => { await deleteLlmKey(status.provider); setTest(null); onChanged(); });
  const check = () => act(async () => setTest(await testLlmKey(status.provider)));
  const id = `key-${status.provider}`;

  return (
    <div className="space-y-2 py-3 first:pt-0 last:pb-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-medium">{title ?? status.label}</span>
        {status.configured ? (
          <StatusBadge variant="success" dot>
            Configurata{status.source === "env" ? " · da .env" : " · in-app"}{status.hint ? ` (${status.hint})` : ""}
            {status.source === "db" && status.updated_at ? ` · ${formatWhen(status.updated_at)}` : ""}
          </StatusBadge>
        ) : <StatusBadge variant="neutral">Non configurata</StatusBadge>}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <FormField id={id} label={status.configured ? "Sostituisci la chiave" : "Chiave API"} className="min-w-56 flex-1">
          <TextInput type="password" autoComplete="off" placeholder="incolla la chiave API" className="max-w-xs" value={value}
            onChange={(e) => setValue(e.target.value)} />
        </FormField>
        <Button size="sm" onClick={save} disabled={busy || !value.trim()}>Salva</Button>
        <Button size="sm" variant="outline" onClick={check} disabled={busy || !status.configured}>Testa</Button>
        {status.source === "db" && <Button size="sm" variant="outline" onClick={remove} disabled={busy}>Rimuovi</Button>}
      </div>
      {test && <InlineMessage tone={test.ok ? "success" : "error"} className="text-xs">{test.ok ? "Chiave valida" : `Test non riuscito: ${test.error ?? "errore sconosciuto"}`}</InlineMessage>}
      {err && <InlineMessage tone="error" className="text-xs">{err}</InlineMessage>}
    </div>
  );
}

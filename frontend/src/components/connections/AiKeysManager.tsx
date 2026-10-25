import { useCallback, useEffect, useState } from "react";
import { AiStatus, LlmKeyStatus, getAiStatus, listLlmKeys, setAiEnabled } from "@/api";
import { ProviderKeyRow } from "@/components/settings/ProviderKeyRow";
import { Switch } from "@/components/ui/switch";
import { publishAiStatus } from "@/lib/aiStatus";
import { useAuthContext } from "@/auth";
import { AiPricesEditor } from "./AiPricesEditor";
import { AiUsagePanel } from "./AiUsagePanel";

/** LLM provider keys of the organization + the AI switch (admin/owner only: the caller gates it). */
export function AiKeysManager() {
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [error, setError] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [usageKey, setUsageKey] = useState(0);
  const { me } = useAuthContext();
  const isOwner = me?.user.role === "owner"; // cap and prices: owner only (the server enforces it too)
  const load = useCallback(() => {
    listLlmKeys().then((k) => { setKeys(k); setError(false); }).catch(() => setError(true));
    // saving or removing a key can change the switch (the last key removed turns the AI off)
    getAiStatus().then((s) => { setAi(s); publishAiStatus(s); }).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const hasKey = keys.some((k) => k.configured);
  async function toggle(next: boolean) {
    setBusy(true); setSwitchError(null);
    try { const s = await setAiEnabled(next); setAi(s); publishAiStatus(s); }
    catch (e) { setSwitchError(e instanceof Error ? e.message : "Operazione non riuscita"); }
    finally { setBusy(false); }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Le chiavi sono cifrate e valgono solo per la tua organizzazione. Le funzioni AI usano solo queste chiavi e partono solo quando premi un bottone.
      </p>
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border p-4">
        <Switch label="AI accesa per l'organizzazione" checked={!!ai?.enabled} disabled={busy || ai === null || (!ai.enabled && !hasKey)} onCheckedChange={toggle} />
        <div className="text-sm">
          <div className="font-medium">AI accesa per l'organizzazione</div>
          {!hasKey && !ai?.enabled && <div className="text-xs text-muted-foreground">Salva almeno una chiave per accendere l'AI</div>}
        </div>
      </div>
      {ai !== null && (
        <>
          <AiUsagePanel canEdit={isOwner} reloadKey={usageKey} />
          <AiPricesEditor canEdit={isOwner} onChanged={() => setUsageKey((k) => k + 1)} />
        </>
      )}
      {switchError && <p role="alert" className="text-sm text-neg">{switchError}</p>}
      {error && <p className="text-sm text-red-600">Impossibile caricare lo stato delle chiavi. Riprova.</p>}
      {keys.map((k) => <ProviderKeyRow key={k.provider} status={k} onChanged={load} />)}
    </div>
  );
}

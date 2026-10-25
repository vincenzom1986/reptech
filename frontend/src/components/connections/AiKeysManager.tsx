import { useCallback, useEffect, useState } from "react";
import { LlmKeyStatus, listLlmKeys } from "@/api";
import { ProviderKeyRow } from "@/components/settings/ProviderKeyRow";

/** LLM provider keys of the organization (admin/owner only: the caller gates it). */
export function AiKeysManager() {
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [error, setError] = useState(false);
  const load = useCallback(() => {
    listLlmKeys().then((k) => { setKeys(k); setError(false); }).catch(() => setError(true));
  }, []);
  useEffect(load, [load]);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Le chiavi sono cifrate e valgono per la tua organizzazione; hanno precedenza su quelle in <code>.env</code>. Possono gestirle solo admin/owner. Il modello si sceglie per funzione (Report/Temi/Ask).
      </p>
      {error && <p className="text-sm text-red-600">Impossibile caricare lo stato delle chiavi. Riprova.</p>}
      {keys.map((k) => <ProviderKeyRow key={k.provider} status={k} onChanged={load} />)}
    </div>
  );
}

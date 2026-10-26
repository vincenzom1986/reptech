import { useCallback, useEffect, useState } from "react";
import { AiStatus, LlmKeyStatus, getAiStatus, listLlmKeys, setAiEnabled, verifyLlmKey } from "@/api";
import { ProviderKeyRow } from "@/components/settings/ProviderKeyRow";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { publishAiStatus } from "@/lib/aiStatus";
import { countKeys, countsText } from "@/lib/keyStatus";
import { useAuthContext } from "@/auth";
import { AiPricesEditor, PRICES_SECTION_ID } from "./AiPricesEditor";
import { AiCapPanel, AiUsagePanel, useAiUsage } from "./AiUsagePanel";

function goToPrices() {
  const el = document.getElementById(PRICES_SECTION_ID);
  if (!el) return;
  if (typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "start" });
  el.focus({ preventScroll: true });
}

/**
 * AI panel of the organization (admin/owner only: the caller gates it), in this order:
 * switch -> keys -> model prices -> monthly cap -> consumi. `onChanged` re-reads the cards of the page.
 */
export function AiKeysManager({ onChanged }: { onChanged?: () => void }) {
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [ai, setAi] = useState<AiStatus | null>(null);
  const [error, setError] = useState(false);
  const [switchError, setSwitchError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [verifyingAll, setVerifyingAll] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [usageKey, setUsageKey] = useState(0);
  const usage = useAiUsage(usageKey);
  const { me } = useAuthContext();
  const isOwner = me?.user.role === "owner"; // cap and prices: owner only (the server enforces it too)
  const load = useCallback(() => {
    listLlmKeys().then((k) => { setKeys(k); setError(false); }).catch(() => setError(true));
    // saving or removing a key can change the switch (the last key removed turns the AI off)
    getAiStatus().then((s) => { setAi(s); publishAiStatus(s); }).catch(() => {});
  }, []);
  useEffect(load, [load]);
  // a real request («Prova una richiesta») is recorded in the consumi: reload them too
  const changed = useCallback(() => { load(); setUsageKey((n) => n + 1); onChanged?.(); }, [load, onChanged]);

  const configured = keys.filter((k) => k.configured);
  const hasKey = configured.length > 0;
  async function toggle(next: boolean) {
    setBusy(true); setSwitchError(null);
    try { const s = await setAiEnabled(next); setAi(s); publishAiStatus(s); onChanged?.(); }
    catch (e) { setSwitchError(e instanceof Error ? e.message : "Operazione non riuscita"); }
    finally { setBusy(false); }
  }
  async function verifyAll() {
    setVerifyingAll(true); setVerifyError(null);
    const failed: string[] = [];
    for (const k of configured) {
      try { await verifyLlmKey(k.provider); } catch { failed.push(k.label); }
    }
    setVerifyingAll(false);
    if (failed.length) setVerifyError(`Verifica non riuscita per: ${failed.join(", ")}. Riprova.`);
    changed();
  }
  const summary = countsText(countKeys(keys));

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
      {switchError && <p role="alert" className="text-sm text-neg">{switchError}</p>}

      <section aria-labelledby="ai-keys-title" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h5 id="ai-keys-title" className="text-sm font-semibold">Chiavi</h5>
            {summary && <p className="text-xs text-muted-foreground">{summary}</p>}
          </div>
          {hasKey && (
            <Button type="button" size="sm" variant="outline" disabled={verifyingAll} onClick={verifyAll}>
              {verifyingAll ? "Verifico le chiavi…" : "Verifica tutte"}
            </Button>
          )}
        </div>
        {verifyError && <p role="alert" className="text-sm text-neg">{verifyError}</p>}
        {error && <p role="alert" className="text-sm text-neg">Impossibile caricare lo stato delle chiavi. Riprova.</p>}
        {keys.map((k) => <ProviderKeyRow key={k.provider} status={k} onChanged={changed} />)}
      </section>

      {ai !== null && (
        <>
          <AiPricesEditor canEdit={isOwner} onChanged={() => setUsageKey((k) => k + 1)} />
          {usage.error && <p role="alert" className="text-sm text-neg">Impossibile caricare i consumi. Riprova.</p>}
          {!usage.summary && !usage.error && <p className="text-sm text-muted-foreground">Caricamento dei consumi…</p>}
          {usage.summary && (
            <>
              <AiCapPanel summary={usage.summary} canEdit={isOwner} onSaved={usage.reload} />
              <AiUsagePanel summary={usage.summary} onGoToPrices={goToPrices} />
            </>
          )}
        </>
      )}
    </div>
  );
}

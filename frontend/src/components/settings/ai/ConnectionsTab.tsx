import { useState } from "react";
import { PlugZap, Save } from "lucide-react";
import { AiDeployment, LlmKeyStatus, RdiLlmTest, RdiValues, testRdiLlm } from "@/api";
import { Button, Card, CardContent, CardFooter, CardHeader, EmptyState, FormField, InlineMessage, TextInput } from "@/design-system";
import { ProviderKeyRow } from "../ProviderKeyRow";
import type { DeploymentChecks } from "./aiHelpers";
import { DeploymentsCard } from "./DeploymentsCard";

export interface ConnectionsTabProps {
  draft: RdiValues;
  onDraft: (key: string, v: string) => void;
  connectionDirty: boolean;
  onSaveConnection: () => Promise<void>;
  keys: LlmKeyStatus[];
  keysError?: string | null;
  onKeysChanged: () => void;
  deployments: AiDeployment[];
  checks: DeploymentChecks;
  onTestDeployment: (d: AiDeployment) => void;
  onSaveDeployments: (list: AiDeployment[]) => Promise<void>;
}

function testMessage(t: RdiLlmTest): string {
  return t.ok ? `Connessione riuscita con ${t.model}: risposta in ${t.latency_ms} ms («${t.reply}»).`
    : `Connessione non riuscita${t.model ? ` con ${t.model}` : ""}: ${t.error}`;
}

/** Connessioni: endpoint e chiave di Azure AI Foundry, deployment dichiarati, chiavi degli altri provider. */
export function ConnectionsTab(p: ConnectionsTabProps) {
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [test, setTest] = useState<RdiLlmTest | null>(null);
  const [testing, setTesting] = useState(false);
  const azure = p.keys.find((k) => k.provider === "azure");
  const others = p.keys.filter((k) => k.provider !== "azure");

  const save = async () => {
    setSaving(true); setMsg(null);
    try { await p.onSaveConnection(); setMsg({ ok: true, text: "Connessione salvata" }); }
    catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }); } finally { setSaving(false); }
  };
  const runTest = () => {
    setTesting(true); setTest(null);
    testRdiLlm(p.draft).then(setTest).catch((e) => setTest({ ok: false, error: String(e.message ?? e) })).finally(() => setTesting(false));
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader title="Azure AI Foundry" description="Endpoint e chiave della risorsa: valgono per tutti i deployment azure/<nome>."
          actions={<Button size="sm" variant="outline" className="h-8 gap-1" disabled={testing || !p.draft.llm_model} onClick={runTest}>
            <PlugZap className="h-3.5 w-3.5" /> {testing ? "Prova in corso…" : "Prova connessione"}</Button>} />
        <CardContent className="space-y-4">
          <FormField id="ai-azure_api_base" label="Endpoint"
            helper="URL della risorsa, es. https://<risorsa>.services.ai.azure.com. Si può incollare anche l'URL completo …/openai/v1/responses: il server lo ripulisce. Vuoto = variabile AZURE_API_BASE del server.">
            <TextInput className="max-w-xl" placeholder="https://<risorsa>.services.ai.azure.com" value={String(p.draft.azure_api_base ?? "")}
              onChange={(e) => p.onDraft("azure_api_base", e.target.value)} />
          </FormField>
          <FormField id="ai-azure_api_version" label="Versione API" helper="Vuoto = 2025-04-01-preview">
            <TextInput className="max-w-xs" value={String(p.draft.azure_api_version ?? "")}
              onChange={(e) => p.onDraft("azure_api_version", e.target.value)} />
          </FormField>
          <div className="border-t border-border pt-4">
            {azure ? <ProviderKeyRow status={azure} title="Chiave Azure AI Foundry" onChanged={p.onKeysChanged} />
              : <p className="text-sm text-muted-foreground">Stato della chiave Azure non disponibile.</p>}
          </div>
          {test && <InlineMessage tone={test.ok ? "success" : "error"}>{testMessage(test)}</InlineMessage>}
          <p className="text-xs text-muted-foreground">La prova usa il modello LLM della scheda Modelli e i valori di questa pagina, anche se non ancora salvati.</p>
        </CardContent>
        <CardFooter>
          <Button size="sm" className="h-8 gap-1" disabled={!p.connectionDirty || saving} onClick={save}>
            <Save className="h-3.5 w-3.5" /> {saving ? "Salvataggio…" : "Salva connessione"}</Button>
          {msg && <InlineMessage tone={msg.ok ? "success" : "error"}>{msg.text}</InlineMessage>}
        </CardFooter>
      </Card>

      <DeploymentsCard deployments={p.deployments} checks={p.checks} onTest={p.onTestDeployment} onSave={p.onSaveDeployments} />

      <Card>
        <CardHeader title="Altri provider"
          description="Chiavi cifrate dell'organizzazione; hanno precedenza su quelle in .env. Il modello si sceglie per funzione (Report, Temi, Chiedi ai dati)." />
        <CardContent className="divide-y divide-border">
          {p.keysError && <InlineMessage tone="error">{p.keysError}</InlineMessage>}
          {others.length === 0 && !p.keysError
            ? <EmptyState title="Nessun altro provider" />
            : others.map((k) => <ProviderKeyRow key={k.provider} status={k} onChanged={p.onKeysChanged} />)}
        </CardContent>
      </Card>
    </div>
  );
}

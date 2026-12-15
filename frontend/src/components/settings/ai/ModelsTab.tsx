import { useState } from "react";
import { PlugZap, TriangleAlert } from "lucide-react";
import { AiDeployment, AiModel, RdiLlmTest, RdiSettingsResponse, RdiValues, testRdiLlm } from "@/api";
import { Button, Card, CardContent, CardHeader, InlineMessage } from "@/design-system";
import { modelFields, residencyProblems } from "./aiHelpers";
import { SettingFields } from "./SettingField";

/** Avvisi di conformità: deployment Global o non dichiarati usati dalla configurazione. */
export function ResidencyWarning({ problems }: { problems: string[] }) {
  if (!problems.length) return null;
  return (
    <Card variant="warning" role="alert">
      <CardContent className="flex gap-3">
        <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn" aria-hidden="true" />
        <div className="space-y-1 text-sm">
          <p className="font-semibold text-warn">Configurazione non utilizzabile con dati reali</p>
          <ul className="list-disc space-y-0.5 pl-5">{problems.map((x) => <li key={x}>{x}</li>)}</ul>
          <p className="text-xs text-muted-foreground">I giri con «Dati reali» vengono bloccati finché i deployment non sono dichiarati Data Zone UE.</p>
        </div>
      </CardContent>
    </Card>
  );
}

export interface ModelsTabProps {
  settings: Pick<RdiSettingsResponse, "schema" | "defaults">;
  models: AiModel[];
  draft: RdiValues;
  deployments: AiDeployment[];
  onChange: (key: string, v: string | number | boolean) => void;
}

/** Modelli: LLM (con prova) ed embedding, con l'avviso di residenza calcolato sui valori in modifica. */
export function ModelsTab({ settings, models, draft, deployments, onChange }: ModelsTabProps) {
  const [test, setTest] = useState<RdiLlmTest | null>(null);
  const [testing, setTesting] = useState(false);
  const fields = modelFields(settings.schema);
  const llm = fields.filter((f) => f.key !== "embedding_model");
  const emb = fields.filter((f) => f.key === "embedding_model");
  const runTest = () => {
    setTesting(true); setTest(null);
    testRdiLlm(draft).then(setTest).catch((e) => setTest({ ok: false, error: String(e.message ?? e) })).finally(() => setTesting(false));
  };
  return (
    <div className="space-y-6">
      <ResidencyWarning problems={residencyProblems(deployments, draft)} />
      <Card>
        <CardHeader title="Modello linguistico (LLM)" description="Usato dai motori LLM e per dare un nome ai topic."
          actions={<Button size="sm" variant="outline" className="h-8 gap-1" disabled={testing || !draft.llm_model} onClick={runTest}>
            <PlugZap className="h-3.5 w-3.5" /> {testing ? "Prova in corso…" : "Prova modello"}</Button>} />
        <CardContent className="py-1">
          <SettingFields fields={llm} values={draft} defaults={settings.defaults} models={models} onChange={onChange} />
          {test && (
            <InlineMessage tone={test.ok ? "success" : "error"} className="pb-3">
              {test.ok ? `Modello raggiungibile (${test.model}): risposta in ${test.latency_ms} ms («${test.reply}»).`
                : `Prova non riuscita${test.model ? ` con ${test.model}` : ""}: ${test.error}`}
            </InlineMessage>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader title="Embedding" description="Rappresentazione dei testi: modelli locali nel worker oppure un deployment Foundry." />
        <CardContent className="py-1">
          <SettingFields fields={emb} values={draft} defaults={settings.defaults} models={models} onChange={onChange} />
        </CardContent>
      </Card>
    </div>
  );
}

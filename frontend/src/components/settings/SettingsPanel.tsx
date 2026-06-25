import { useEffect, useState } from "react";
import { LlmKeyStatus, listLlmKeys } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProviderKeyRow } from "./ProviderKeyRow";

export function SettingsPanel() {
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [reload, setReload] = useState(0);
  useEffect(() => { listLlmKeys().then(setKeys).catch(() => setKeys([])); }, [reload]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Chiavi LLM</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Le chiavi sono cifrate e valgono per tutta l'app. Una chiave salvata qui ha precedenza su quella in <code>.env</code>.
        </p>
        {keys.map((k) => (
          <ProviderKeyRow key={k.provider} status={k} onChanged={() => setReload((n) => n + 1)} />
        ))}
      </CardContent>
    </Card>
  );
}

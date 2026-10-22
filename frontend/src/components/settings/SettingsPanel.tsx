import { useEffect, useState } from "react";
import { LlmKeyStatus, listLlmKeys } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProviderKeyRow } from "./ProviderKeyRow";
import { useAuthContext } from "@/auth";
import { MembersSection } from "./MembersSection";
import { BrandwatchTokenSection } from "./BrandwatchTokenSection";

export function SettingsPanel() {
  const { me } = useAuthContext();
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [error, setError] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    listLlmKeys()
      .then((k) => {
        setKeys(k);
        setError(false);
      })
      .catch(() => setError(true));
  }, [reload]);

  const canManage = me && (me.user.role === "owner" || me.user.role === "admin");

  if (!canManage) {
    return (
      <div className="space-y-6">
        <BrandwatchTokenSection />
        <Card>
          <CardHeader>
            <CardTitle>Impostazioni</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">Solo i responsabili dell'organizzazione gestiscono membri e chiavi.</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <BrandwatchTokenSection />
      {me && <MembersSection me={me} />}
      <Card>
        <CardHeader>
          <CardTitle>Chiavi LLM</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <p className="text-sm text-muted-foreground">
            Le chiavi sono cifrate e valgono per la tua organizzazione; hanno precedenza su quelle in <code>.env</code>. Possono gestirle solo admin/owner. Il modello si sceglie per funzione (Report/Temi/Ask).
          </p>
          {error && <p className="text-sm text-red-600">Impossibile caricare lo stato delle chiavi. Riprova.</p>}
          {keys.map((k) => (
            <ProviderKeyRow key={k.provider} status={k} onChanged={() => setReload((n) => n + 1)} />
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

import { useEffect, useState } from "react";
import { LlmKeyStatus, listLlmKeys } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ProviderKeyRow } from "./ProviderKeyRow";
import { useAuthContext } from "@/auth";
import { MembersSection } from "./MembersSection";
import { BrandwatchTokenSection } from "./BrandwatchTokenSection";
import type { ConnectionManage } from "@/lib/connections";
import { Button } from "@/components/ui/button";

function ConnectionsPointer({ onGo, target }: { onGo?: (focus: ConnectionManage) => void; target: ConnectionManage }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Collegamenti e chiavi AI</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm text-muted-foreground">
          L'accesso a Brandwatch, le fonti automatiche e le chiavi dei modelli AI si gestiscono in Collegamenti.
        </p>
        <Button variant="outline" size="sm" onClick={() => onGo?.(target)}>Gestisci in Collegamenti</Button>
      </CardContent>
    </Card>
  );
}

export function SettingsPanel({ kind, onGo }: { kind?: "listening" | "reptech"; onGo?: (focus: ConnectionManage) => void }) {
  // undefined (no project selected) keeps the full inline controls, like reptech
  const listening = kind === "listening";
  const { me } = useAuthContext();
  const [keys, setKeys] = useState<LlmKeyStatus[]>([]);
  const [error, setError] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    if (listening) return; // the keys card exists only for RepTech projects
    listLlmKeys()
      .then((k) => {
        setKeys(k);
        setError(false);
      })
      .catch(() => setError(true));
  }, [reload, listening]);

  const canManage = me && (me.user.role === "owner" || me.user.role === "admin");

  if (!canManage) {
    return (
      <div className="space-y-6">
        {listening ? <ConnectionsPointer onGo={onGo} target={canManage ? "ai-keys" : "brandwatch"} /> : <BrandwatchTokenSection />}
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
      {listening ? <ConnectionsPointer onGo={onGo} target={canManage ? "ai-keys" : "brandwatch"} /> : <BrandwatchTokenSection />}
      {me && <MembersSection me={me} />}
      {!listening && <Card>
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
      </Card>}
    </div>
  );
}

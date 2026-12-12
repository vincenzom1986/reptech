import { Me } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PasswordForm } from "@/components/service/PasswordForm";

/** Password assegnata o scaduta: finché non viene cambiata l'applicazione non si apre (RNF-SEC-OBB-003). */
export function PasswordChangeScreen({ me, onChanged, onLogout }: { me: Me; onChanged: () => void; onLogout: () => void }) {
  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-md">
        <CardHeader><CardTitle>Cambia la password</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm text-muted-foreground">
            La password di {me.user.email} è scaduta oppure è stata assegnata: per continuare scegline una nuova.
          </p>
          <PasswordForm rules={me.password?.rules} onChanged={onChanged} />
          <Button variant="ghost" size="sm" onClick={onLogout}>Esci</Button>
        </CardContent>
      </Card>
    </div>
  );
}

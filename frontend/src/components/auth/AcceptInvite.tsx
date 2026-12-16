import { useEffect, useState } from "react";
import { acceptInvite, getPasswordRules } from "@/api";
import { passwordProblems } from "@/lib/service";
import { AuthState } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function AcceptInvite({ token, refresh }: { token: string; refresh: AuthState["refresh"] }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [rules, setRules] = useState<{ strict: boolean; min_length: number }>();
  useEffect(() => { getPasswordRules().then(setRules).catch(() => undefined); }, []);   // senza regole decide il server

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const missing = passwordProblems(password, rules);
    if (missing.length) { setError(`Alla password manca: ${missing.join(", ")}.`); return; }
    setError(null);
    setLoading(true);
    try {
      await acceptInvite(token, name, password);
      await refresh();
      window.history.replaceState({}, "", "/");
    } catch (err: unknown) {
      const { status, detail } = err as { status?: number; detail?: string | null };
      if (status === 400) setError("Invito non valido o scaduto.");
      else if (status === 409) setError("Email già registrata.");
      else if (status === 422 && detail) setError(detail);
      else setError("Errore. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-center">Accetta invito</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="invite-name">Nome</Label>
              <Input id="invite-name" type="text" value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="invite-password">Password</Label>
              <Input id="invite-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password"
                aria-describedby={rules?.strict ? "invite-password-rules" : undefined} />
              {rules?.strict && <p id="invite-password-rules" className="text-xs text-muted-foreground">
                {`Almeno ${rules.min_length} caratteri, con una minuscola, una maiuscola, una cifra e un carattere speciale.`}</p>}
            </div>
            {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Attivazione…" : "Attiva account"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

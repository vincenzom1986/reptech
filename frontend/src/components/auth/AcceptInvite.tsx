import { useState } from "react";
import { acceptInvite } from "@/api";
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

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await acceptInvite(token, name, password);
      await refresh();
      window.history.replaceState({}, "", "/");
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      if (status === 400) setError("Invito non valido o scaduto.");
      else if (status === 409) setError("Email già registrata.");
      else setError("Errore. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-lg text-center">Accetta invito</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="invite-name">Nome</Label>
              <Input id="invite-name" type="text" value={name} onChange={(e) => setName(e.target.value)} required autoComplete="name" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="invite-password">Password</Label>
              <Input id="invite-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Attivazione…" : "Attiva account"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

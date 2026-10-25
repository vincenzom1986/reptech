import { useState } from "react";
import { register } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function RegisterForm({ onBack }: { onBack: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgName, setOrgName] = useState("");
  const [loading, setLoading] = useState(false);
  const [devLink, setDevLink] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await register(email, password, orgName || undefined);
      setDevLink(res.dev_link ?? null);
      setDone(true);
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      if (status === 409) setError("Email già registrata.");
      else setError("Registrazione fallita. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  if (done) {
    return (
      <div className="grid min-h-screen place-items-center bg-background p-4">
        <Card className="w-full max-w-sm">
          <CardHeader>
            <CardTitle className="text-lg text-center">Registrazione completata</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-center">
            <p className="text-sm text-muted-foreground">Controlla la tua email per verificare l'account.</p>
            {devLink && (
              <p className="text-xs text-muted-foreground">
                [dev] <a href={devLink} className="text-primary underline break-all">{devLink}</a>
              </p>
            )}
            <button onClick={onBack} className="text-sm text-primary hover:underline">
              Torna al login
            </button>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-lg text-center">Crea account</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="reg-email">Email</Label>
              <Input id="reg-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="reg-password">Password</Label>
              <Input id="reg-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="org-name">
                Nome organizzazione <span className="text-muted-foreground">(opzionale)</span>
              </Label>
              <Input id="org-name" type="text" value={orgName} onChange={(e) => setOrgName(e.target.value)} placeholder="La tua azienda" />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Registrazione…" : "Registrati"}
            </Button>
          </form>
          <div className="mt-4 text-center">
            <button onClick={onBack} className="text-sm text-muted-foreground hover:underline">
              Hai già un account? Accedi
            </button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

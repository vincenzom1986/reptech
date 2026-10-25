import { useState } from "react";
import { requestReset, confirmReset } from "@/api";
import { AuthState } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type Props =
  | { mode: "request"; onBack?: () => void; token?: never; refresh?: never }
  | { mode: "confirm"; token: string; refresh: AuthState["refresh"]; onBack?: never };

export function ResetForm({ mode, token, refresh, onBack }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [devLink, setDevLink] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleRequest(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await requestReset(email);
      setDevLink(res.dev_link ?? null);
      setDone(true);
    } catch {
      setError("Errore. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  async function handleConfirm(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await confirmReset(token!, password);
      setDone(true);
      if (refresh) {
        await refresh();
        window.history.replaceState({}, "", "/");
      }
    } catch {
      setError("Token non valido o scaduto.");
    } finally {
      setLoading(false);
    }
  }

  if (mode === "request") {
    if (done) {
      return (
        <div className="grid min-h-screen place-items-center bg-background p-4">
          <Card className="w-full max-w-sm">
            <CardHeader>
              <CardTitle className="text-lg text-center">Email inviata</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-center">
              <p className="text-sm text-muted-foreground">Controlla la tua email per il link di recupero.</p>
              {devLink && (
                <p className="text-xs text-muted-foreground">
                  [dev] <a href={devLink} className="text-primary underline break-all">{devLink}</a>
                </p>
              )}
              {onBack && (
                <button onClick={onBack} className="text-sm text-primary hover:underline">
                  Torna al login
                </button>
              )}
            </CardContent>
          </Card>
        </div>
      );
    }
    return (
      <div className="grid min-h-screen place-items-center bg-background p-4">
        <Card className="w-full max-w-sm">
          <CardHeader>
            <CardTitle className="text-lg text-center">Recupero password</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleRequest} className="space-y-4">
              <div className="space-y-1">
                <Label htmlFor="reset-email">Email</Label>
                <Input id="reset-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
              </div>
              {error && <p className="text-sm text-red-600">{error}</p>}
              <Button type="submit" className="w-full" disabled={loading}>
                {loading ? "Invio…" : "Invia link di recupero"}
              </Button>
            </form>
            {onBack && (
              <div className="mt-4 text-center">
                <button onClick={onBack} className="text-sm text-muted-foreground hover:underline">
                  Torna al login
                </button>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  // Confirm mode
  if (done) {
    return (
      <div className="grid min-h-screen place-items-center bg-background p-4">
        <Card className="w-full max-w-sm">
          <CardHeader>
            <CardTitle className="text-lg text-center">Password aggiornata</CardTitle>
          </CardHeader>
          <CardContent className="text-center">
            <p className="text-sm text-muted-foreground">Password aggiornata. Accedi all'app.</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-lg text-center">Nuova password</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleConfirm} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="new-password">Nuova password</Label>
              <Input id="new-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="new-password" />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Salvataggio…" : "Aggiorna password"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

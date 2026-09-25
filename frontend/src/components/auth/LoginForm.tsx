import { useState } from "react";
import { login } from "@/api";
import { AuthState } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useBranding } from "@/lib/branding";
import { RegisterForm } from "./RegisterForm";
import { ResetForm } from "./ResetForm";

export function LoginForm({ refresh }: { refresh: AuthState["refresh"] }) {
  const brand = useBranding();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [view, setView] = useState<"login" | "register" | "reset">("login");

  if (view === "register") return <RegisterForm onBack={() => setView("login")} />;
  if (view === "reset") return <ResetForm mode="request" onBack={() => setView("login")} />;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email, password);
      await refresh();
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      if (status === 401) setError("Credenziali non valide.");
      else if (status === 403) setError("Email non verificata. Controlla la tua casella di posta.");
      else setError("Errore di accesso. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle className="text-center">{brand.name}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
            </div>
            {error && <p className="text-sm text-red-600">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Accesso…" : "Accedi"}
            </Button>
          </form>
          <div className="mt-4 flex flex-col gap-2 text-center text-sm">
            <button onClick={() => setView("reset")} className="text-muted-foreground hover:text-foreground underline-offset-2 hover:underline">
              Password dimenticata?
            </button>
            <button onClick={() => setView("register")} className="text-primary hover:underline">
              Crea un account
            </button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

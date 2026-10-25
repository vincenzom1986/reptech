import { useEffect, useState } from "react";
import { getLoginNotice, login, LoginNotice } from "@/api";
import { parseHelpBody } from "@/lib/helpText";
import { AuthState } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loader2 } from "lucide-react";
import { useBranding } from "@/lib/branding";
import { loginCopy } from "@/lib/loginCopy";
import { AuthIntro } from "./AuthIntro";
import { RegisterForm } from "./RegisterForm";
import { ResetForm } from "./ResetForm";

export function LoginForm({ refresh }: { refresh: AuthState["refresh"] }) {
  const brand = useBranding();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [view, setView] = useState<"login" | "register" | "reset">("login");
  const [notice, setNotice] = useState<LoginNotice | null>(null);
  const [accepted, setAccepted] = useState(false);
  useEffect(() => { getLoginNotice().then(setNotice).catch(() => setNotice(null)); }, []);

  if (view === "register") return <RegisterForm onBack={() => setView("login")} />;
  if (view === "reset") return <ResetForm mode="request" onBack={() => setView("login")} />;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (notice?.require_accept && !accepted) {
      setError("Per accedere occorre accettare le condizioni d'uso.");
      return;
    }
    setLoading(true);
    try {
      await login(email, password, notice?.require_accept ? notice.version : undefined);
      await refresh();
    } catch (err: unknown) {
      const { status, detail } = err as { status?: number; detail?: string };
      if (detail && (status === 401 || status === 403 || status === 422)) setError(detail);
      else if (status === 401) setError("Credenziali non valide.");
      else if (status === 403) setError("E-mail non verificata: controlla la tua casella di posta.");
      else setError("Errore di accesso. Riprova.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <div className={`w-full space-y-6 ${notice ? "max-w-md" : "max-w-sm"}`}>
      <AuthIntro {...loginCopy(brand)} />
      <Card>
        <CardHeader>
          <CardTitle className="text-center">Accedi</CardTitle>
        </CardHeader>
        <CardContent>
          {notice && (
            <section aria-labelledby="notice-title" className="mb-4 max-h-60 overflow-y-auto rounded-md border border-border bg-muted/40 p-3 text-sm" tabIndex={0}>
              <h2 id="notice-title" className="mb-1 font-medium">{notice.title || "Informativa"}</h2>
              <div className="space-y-2 leading-relaxed">
                {parseHelpBody(notice.text).map((b, i) => b.kind === "p"
                  ? <p key={i}>{b.text}</p>
                  : <ul key={i} className="list-disc pl-5">{b.items.map((it, j) => <li key={j}>{it}</li>)}</ul>)}
              </div>
            </section>
          )}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" placeholder="nome@azienda.com" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="password">Password</Label>
              <Input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
            </div>
            {notice?.require_accept && (
              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" className="mt-1" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} aria-required="true" />
                <span>Ho letto e accetto {notice.title ? `«${notice.title}»` : "le condizioni d'uso"}.</span>
              </label>
            )}
            {/* fixed slot under the fields: errors and "in progress" appear here, so the user always sees what happened */}
            <div className="min-h-5 text-sm" aria-live="polite">
              {error
                ? <p role="alert" className="text-destructive">{error}</p>
                : loading ? <p className="text-muted-foreground">Verifico le credenziali…</p> : null}
            </div>
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? <><Loader2 className="animate-spin" aria-hidden="true" /> Accesso in corso…</> : "Accedi"}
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
    </div>
  );
}

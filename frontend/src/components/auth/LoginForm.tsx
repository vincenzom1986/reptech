import { useEffect, useState } from "react";
import { getLoginNotice, login, LoginNotice, samlLoginUrl } from "@/api";
import { samlErrorMessage } from "@/lib/service";
import { parseHelpBody } from "@/lib/helpText";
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
  const [error, setError] = useState<string | null>(() => samlErrorMessage(new URLSearchParams(window.location.search).get("saml_error")));
  const [local, setLocal] = useState(false);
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
      <Card className={`w-full ${notice ? "max-w-md" : "max-w-sm"}`}>
        <CardHeader>
          <CardTitle className="text-center">{brand.name}</CardTitle>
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
          {brand.saml && !local && (
            <div className="space-y-4">
              {notice?.require_accept && (
                <label className="flex items-start gap-2 text-sm">
                  <input type="checkbox" className="mt-1" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} aria-required="true" />
                  <span>Ho letto e accetto {notice.title ? `«${notice.title}»` : "le condizioni d'uso"}.</span>
                </label>
              )}
              {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
              <Button className="w-full" onClick={() => {
                if (notice?.require_accept && !accepted) { setError("Per accedere occorre accettare le condizioni d'uso."); return; }
                window.location.assign(samlLoginUrl(notice?.require_accept ? notice.version : undefined));
              }}>Accedi con l'account della Banca</Button>
              <p className="text-center text-sm">
                <button onClick={() => { setLocal(true); setError(null); }} className="text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">
                  Accesso per gli amministratori del servizio
                </button>
              </p>
            </div>
          )}
          {(!brand.saml || local) && <>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <Label htmlFor="email">Email</Label>
              <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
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
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Accesso…" : "Accedi"}
            </Button>
          </form>
          <div className="mt-4 flex flex-col gap-2 text-center text-sm">
            <button onClick={() => setView("reset")} className="text-muted-foreground hover:text-foreground underline-offset-2 hover:underline">
              Password dimenticata?
            </button>
            {!brand.saml && (
              <button onClick={() => setView("register")} className="text-primary hover:underline">
                Crea un account
              </button>
            )}
            {brand.saml && (
              <button onClick={() => { setLocal(false); setError(null); }} className="text-muted-foreground underline-offset-2 hover:text-foreground hover:underline">
                Torna all'accesso con l'account della Banca
              </button>
            )}
          </div>
          </>}
        </CardContent>
      </Card>
    </div>
  );
}

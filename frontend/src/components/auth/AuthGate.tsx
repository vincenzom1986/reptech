import { ReactNode, useEffect } from "react";
import { useAuth, AuthContext } from "@/auth";
import { LoginForm } from "./LoginForm";
import { VerifyScreen } from "./VerifyScreen";
import { ResetForm } from "./ResetForm";
import { AcceptInvite } from "./AcceptInvite";
import { PasswordChangeScreen } from "./PasswordChangeScreen";

function Spinner() {
  return (
    <div className="grid min-h-screen place-items-center">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" />
    </div>
  );
}

/** Pagina di cortesia quando il servizio non risponde (RNF-LIV-OBB-004): riprova da sola ogni 30 secondi. */
export function CourtesyScreen({ onRetry }: { onRetry: () => void }) {
  useEffect(() => {
    const t = window.setInterval(onRetry, 30_000);
    return () => window.clearInterval(t);
  }, [onRetry]);
  return (
    <div className="grid min-h-screen place-items-center bg-background p-4">
      <main className="max-w-lg rounded-lg border border-border bg-card p-8" role="alert">
        <h1 className="text-xl font-semibold">Il servizio non è al momento disponibile</h1>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
          Stiamo lavorando per ripristinarlo nel più breve tempo possibile. La pagina riprova da sola ogni 30 secondi;
          per informazioni è a disposizione l'Help Desk.
        </p>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground" lang="en">
          The service is temporarily unavailable. This page retries automatically every 30 seconds.
        </p>
        <button onClick={onRetry} className="mt-5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-muted">Riprova adesso</button>
      </main>
    </div>
  );
}

export function AuthGate({ children }: { children: ReactNode }) {
  const auth = useAuth();
  const { me, loading, refresh } = auth;

  const pathname = window.location.pathname;
  const search = window.location.search;
  const params = new URLSearchParams(search);

  // Token-bearing paths — serve even when not logged in
  if (pathname === "/auth/verify") {
    const token = params.get("token") ?? "";
    return (
      <AuthContext.Provider value={auth}>
        <VerifyScreen token={token} />
      </AuthContext.Provider>
    );
  }

  if (pathname === "/auth/reset") {
    const token = params.get("token") ?? "";
    return (
      <AuthContext.Provider value={auth}>
        <ResetForm mode="confirm" token={token} refresh={refresh} />
      </AuthContext.Provider>
    );
  }

  if (pathname === "/auth/accept-invite") {
    const token = params.get("token") ?? "";
    return (
      <AuthContext.Provider value={auth}>
        <AcceptInvite token={token} refresh={refresh} />
      </AuthContext.Provider>
    );
  }

  if (loading) return <Spinner />;

  if (!me && auth.unavailable) return <CourtesyScreen onRetry={refresh} />;

  if (!me) {
    return (
      <AuthContext.Provider value={auth}>
        <LoginForm refresh={refresh} />
      </AuthContext.Provider>
    );
  }

  if (me.password?.must_change) {
    return (
      <AuthContext.Provider value={auth}>
        <PasswordChangeScreen me={me} onChanged={refresh} onLogout={auth.logout} />
      </AuthContext.Provider>
    );
  }

  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}

import { ReactNode } from "react";
import { useAuth, AuthContext } from "@/auth";
import { LoginForm } from "./LoginForm";
import { VerifyScreen } from "./VerifyScreen";
import { ResetForm } from "./ResetForm";
import { AcceptInvite } from "./AcceptInvite";

function Spinner() {
  return (
    <div className="grid min-h-screen place-items-center" role="status">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary border-t-transparent" aria-hidden="true" />
      <span className="sr-only">Caricamento…</span>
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

  if (!me) {
    return (
      <AuthContext.Provider value={auth}>
        <LoginForm refresh={refresh} />
      </AuthContext.Provider>
    );
  }

  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}

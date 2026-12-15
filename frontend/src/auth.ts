import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { Me, getMe, logout as apiLogout } from "@/api";

export interface AuthState {
  me: Me | null;
  loading: boolean;
  /** il backend non risponde (rete o 502/503/504): si mostra la pagina di cortesia, non il login */
  unavailable: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthState>({
  me: null,
  loading: true,
  unavailable: false,
  refresh: async () => {},
  logout: async () => {},
});

/** Senza risposta (errore di rete) o con 502/503/504 il servizio è giù; 401 e simili sono risposte normali. */
export function isUnavailable(status: number | undefined): boolean {
  return status === undefined || status === 502 || status === 503 || status === 504;
}

export function useAuth(): AuthState {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [unavailable, setUnavailable] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const data = await getMe();
      setMe(data);
      setUnavailable(false);
    } catch (err) {
      setMe(null);
      setUnavailable(isUnavailable((err as { status?: number }).status));
    }
  }, []);

  useEffect(() => {
    refresh().finally(() => setLoading(false));
  }, [refresh]);

  useEffect(() => {
    function onUnauthorized() {
      setMe(null);
    }
    window.addEventListener("auth:unauthorized", onUnauthorized);
    return () => window.removeEventListener("auth:unauthorized", onUnauthorized);
  }, []);

  const doLogout = useCallback(async () => {
    await apiLogout();
    setMe(null);
  }, []);

  return { me, loading, unavailable, refresh, logout: doLogout };
}

export function useAuthContext(): AuthState {
  return useContext(AuthContext);
}

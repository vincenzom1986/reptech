import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { Me, getMe, logout as apiLogout } from "@/api";
import { resetAiStatus } from "@/lib/aiStatus";

export interface AuthState {
  me: Me | null;
  loading: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthState>({
  me: null,
  loading: true,
  refresh: async () => {},
  logout: async () => {},
});

export function useAuth(): AuthState {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const data = await getMe();
      setMe(data);
    } catch {
      setMe(null);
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
    resetAiStatus();
    setMe(null);
  }, []);

  return { me, loading, refresh, logout: doLogout };
}

export function useAuthContext(): AuthState {
  return useContext(AuthContext);
}

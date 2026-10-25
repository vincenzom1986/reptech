import { useCallback, useEffect, useState } from "react";
import { getLensRows } from "@/api";
import type { LensPayload } from "@/lib/lens";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

export type LensDataState =
  | { status: "loading"; slow: boolean }
  | { status: "error"; message: string }
  | { status: "ready"; payload: LensPayload };

/** Loads GET /lens/rows for a project. Ignores stale responses (project change / unmount); `retry` reloads. */
export function useLensData(projectId: number): { state: LensDataState; retry: () => void } {
  const [state, setState] = useState<LensDataState>({ status: "loading", slow: false });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    setState({ status: "loading", slow: false });
    const slowTimer = setTimeout(() => { if (alive) setState((s) => (s.status === "loading" ? { status: "loading", slow: true } : s)); }, 15_000);
    withTimeout(getLensRows(projectId), 120_000)
      .then((payload) => { if (alive) setState({ status: "ready", payload }); })
      .catch((e) => {
        if (!alive) return;
        setState({
          status: "error",
          message: e instanceof TimeoutError ? "Il caricamento sta richiedendo troppo tempo." : "Impossibile caricare i dati.",
        });
      })
      .finally(() => clearTimeout(slowTimer));
    return () => { alive = false; clearTimeout(slowTimer); };
  }, [projectId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { state, retry };
}

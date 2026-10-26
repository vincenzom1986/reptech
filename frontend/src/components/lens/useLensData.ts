import { useCallback, useEffect, useRef, useState } from "react";
import { getLensRows } from "@/api";
import type { LensPayload } from "@/lib/lens";
import { lensRebuildDecision } from "@/lib/lens/themesState";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

export type LensDataState =
  | { status: "loading"; slow: boolean }
  | { status: "error"; message: string }
  | { status: "ready"; payload: LensPayload };

/** Loads GET /lens/rows for a project. Ignores stale responses (project change / unmount); `retry` reloads. */
export function useLensData(projectId: number): { state: LensDataState; retry: () => void; refresh: () => void } {
  const [state, setState] = useState<LensDataState>({ status: "loading", slow: false });
  const [attempt, setAttempt] = useState(0);
  const gen = useRef(0);          // bumped on project change / unmount: late silent responses are dropped
  const rebuildStart = useRef<number | null>(null);

  useEffect(() => {
    let alive = true;
    const myGen = ++gen.current;
    rebuildStart.current = null;
    setState({ status: "loading", slow: false });
    const slowTimer = setTimeout(() => { if (alive) setState((s) => (s.status === "loading" ? { status: "loading", slow: true } : s)); }, 15_000);
    withTimeout(getLensRows(projectId), 120_000)
      .then((payload) => { if (alive) setState({ status: "ready", payload }); })
      .catch((e) => {
        if (!alive) return;
        setState({
          status: "error",
          message: e instanceof TimeoutError ? "Il caricamento è troppo lento: riprova tra poco." : "Non riesco a caricare i dati: riprova.",
        });
      })
      .finally(() => clearTimeout(slowTimer));
    return () => { alive = false; gen.current++; void myGen; clearTimeout(slowTimer); };
  }, [projectId, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // silent reload: keeps what is on screen (and the filters) and swaps the rows in when they arrive
  const refresh = useCallback(() => {
    const g = gen.current;
    getLensRows(projectId).then((payload) => { if (g === gen.current) setState({ status: "ready", payload }); }).catch(() => {});
  }, [projectId]);

  // While the server applies the themes the rows come without them: ask again every 5 s (10 min at most).
  const rebuilding = state.status === "ready" && !!state.payload.themes_rebuilding;
  useEffect(() => {
    if (!rebuilding) { rebuildStart.current = null; return; }
    if (rebuildStart.current === null) rebuildStart.current = Date.now();
    const d = lensRebuildDecision(true, Date.now() - rebuildStart.current);
    if (!d.poll) return;
    const t = setTimeout(refresh, d.delayMs);
    return () => clearTimeout(t);
  }, [rebuilding, state, refresh]);
  return { state, retry, refresh };
}

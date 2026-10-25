import { ThemeValidationError, type ThemeServerError, type ThemesStatus } from "@/api";

export type SavePhase =
  | { kind: "idle" }
  | { kind: "saving" }
  | { kind: "applying" }
  | { kind: "invalid"; message: string; errors: ThemeServerError[] }
  | { kind: "error"; message: string }
  | { kind: "timeout" }
  | { kind: "done" };

export const POLL_MS = 2000;
export const POLL_TIMEOUT_MS = 10 * 60 * 1000;

/** Save -> poll the store status -> done, with explicit transitions (no React, no timers of its own: testable).
 *  `save()` runs at most once at a time; `cancel()` (unmount) stops the polling for good. */
export function createThemeSaveController(opts: {
  save: () => Promise<unknown>;
  status: () => Promise<ThemesStatus>;
  sleep: (ms: number) => Promise<void>;
  onChange: (p: SavePhase) => void;
  onSaved: () => void;
  pollMs?: number;
  timeoutMs?: number;
}) {
  const pollMs = opts.pollMs ?? POLL_MS;
  const timeoutMs = opts.timeoutMs ?? POLL_TIMEOUT_MS;
  let phase: SavePhase = { kind: "idle" };
  let cancelled = false;
  let running = false;
  const set = (p: SavePhase) => { phase = p; if (!cancelled) opts.onChange(p); };

  async function poll() {
    set({ kind: "applying" });
    let elapsed = 0;
    while (elapsed < timeoutMs) {
      try {
        const s = await opts.status();
        if (cancelled) return;
        // a failed server-side rebuild clears the flag but leaves the store invalid: stop waiting (next GET /themes self-heals)
        if (s.store_valid || !s.rebuilding) { set({ kind: "done" }); opts.onSaved(); return; }
      } catch { if (cancelled) return; /* transient: keep polling */ }
      await opts.sleep(pollMs);
      if (cancelled) return;
      elapsed += pollMs;
    }
    set({ kind: "timeout" });
  }

  return {
    phase: () => phase,
    async save() {
      if (running) return;
      running = true;
      try {
        set({ kind: "saving" });
        try { await opts.save(); }
        catch (e) {
          if (e instanceof ThemeValidationError) set({ kind: "invalid", message: e.message, errors: e.errors });
          else set({ kind: "error", message: e instanceof Error ? e.message : "Salvataggio non riuscito" });
          return;
        }
        if (cancelled) return;
        await poll();
      } finally { running = false; }
    },
    /** «Riprova» after a timeout: polls again, never saves again. */
    async retry() {
      if (running || phase.kind !== "timeout") return;
      running = true;
      try { await poll(); } finally { running = false; }
    },
    cancel() { cancelled = true; },
  };
}

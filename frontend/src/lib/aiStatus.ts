import { useCallback, useEffect, useState } from "react";
import { AiError, AiStatus, getAiStatus } from "@/api";
import { formatEur } from "@/lib/aiEstimate";

export type AiActionState = "loading" | "hidden" | "hint" | "ready";

/** null = still loading; AI off -> admins see a hint, everyone else sees nothing; AI on -> the button. */
export function aiActionState(status: AiStatus | null): AiActionState {
  if (status === null) return "loading";
  if (status.enabled) return "ready";
  return status.can_manage ? "hint" : "hidden";
}

/** Text to show for a failed AI call: the server's sentence for AI errors (409), otherwise the given fallback. */
export function aiErrorText(e: unknown, fallback: string): string {
  if (e instanceof AiError) return e.message;
  if (e instanceof Error && e.message && !/ failed: \d+$/.test(e.message)) return e.message;
  return fallback;
}

// One request per session: every AI button shares the same promise. A failure is not kept (next mount retries).
let cached: Promise<AiStatus> | null = null;
const listeners = new Set<(s: AiStatus) => void>();

export function loadAiStatus(): Promise<AiStatus> {
  if (!cached) cached = getAiStatus().catch((e) => { cached = null; throw e; });
  return cached;
}

/** Called on logout/401: the next user must not see the previous user's AI state. */
export function resetAiStatus(): void {
  cached = null;
}

/** Called after the switch changes: drops the cache and tells every mounted AI button. */
export function publishAiStatus(s: AiStatus): void {
  cached = Promise.resolve(s);
  listeners.forEach((l) => l(s));
}

export function useAiStatus(): { status: AiStatus | null; refresh: () => void } {
  const [status, setStatus] = useState<AiStatus | null>(null);
  useEffect(() => {
    let alive = true;
    const on = (s: AiStatus) => { if (alive) setStatus(s); };
    listeners.add(on);
    loadAiStatus().then(on).catch(() => {});
    return () => { alive = false; listeners.delete(on); };
  }, []);
  const refresh = useCallback(() => {
    cached = null;
    loadAiStatus().then((s) => listeners.forEach((l) => l(s))).catch(() => {});
  }, []);
  return { status, refresh };
}

/** Label for a job that ended with status "stopped" (it stopped because the AI was turned off, or the cap was reached). */
export function stoppedText(reason?: string | null): string {
  if (reason === "ai_disabled") return "Interrotto (AI spenta)";
  if (reason === "no_provider") return "Interrotto (nessuna chiave AI)";
  if (reason === "cap_reached") return "Interrotto (tetto mensile AI raggiunto)";
  return "Interrotto";
}

export interface AiChipModel { label: string; tone: "off" | "on" | "warn"; href: boolean }

/** What the top-bar chip says. null = status still unknown (render nothing). Amounts only for who can manage the AI. */
export function aiChipModel(status: AiStatus | null): AiChipModel | null {
  if (status === null) return null;
  const href = status.can_manage;
  if (!status.enabled) return { label: "AI spenta", tone: "off", href };
  if (status.cap_exceeded) return { label: "AI accesa \u00b7 tetto del mese raggiunto", tone: "warn", href };
  let label = "AI accesa";
  if (href && typeof status.spent_month_eur === "number") {
    label += ` \u00b7 ${formatEur(status.spent_month_eur)} questo mese`;
    const n = status.unpriced_calls_month ?? 0;
    if (n > 0) label += ` \u00b7 ${n} ${n === 1 ? "chiamata senza prezzo" : "chiamate senza prezzo"}`;
  }
  return { label, tone: "on", href };
}

export interface AiChipCompact extends AiChipModel { detail: string }

/** Sidebar version: only «AI accesa» / «AI spenta» is visible; amounts, cap and unpriced calls stay in `detail` (title + screen readers). */
export function compactChip(m: AiChipModel): AiChipCompact {
  const short = m.tone === "warn" ? "AI \u00b7 tetto raggiunto" : m.label.split(" \u00b7 ")[0];
  return { ...m, label: short, detail: m.label };
}

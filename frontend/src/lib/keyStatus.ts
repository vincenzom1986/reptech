import type { LlmKeyCheck, LlmKeyStatus } from "@/api";
import { formatDateTimeIt } from "@/lib/dateIt";

/** What a saved key is worth today. none = no key saved. */
export type KeyHealth = "ok" | "problem" | "unverified" | "none";

/** Outcomes that need the user to act (the key is refused, lacks permissions or has no credit). */
const PROBLEM_CODES = new Set(["invalid", "forbidden", "credit"]);

/** The most recent of the two checks (free verification and real request). */
export function lastCheck(k: Pick<LlmKeyStatus, "auth" | "request">): LlmKeyCheck | null {
  const a = k.auth ?? null, r = k.request ?? null;
  if (!a || !r) return a ?? r;
  return (r.at ?? "") > (a.at ?? "") ? r : a;
}

/**
 * The latest check failed for a reason the user must fix -> problem;
 * otherwise a key accepted at least once (or whose latest check worked) -> ok;
 * never checked, or only failed for a temporary reason (network, too many requests) -> unverified.
 */
export function keyHealth(k: Pick<LlmKeyStatus, "configured" | "auth" | "request">): KeyHealth {
  if (!k.configured) return "none";
  const last = lastCheck(k);
  if (last && !last.ok && PROBLEM_CODES.has(last.code)) return "problem";
  if (last?.ok || k.auth?.ok) return "ok";
  return "unverified";
}

export interface KeyCounts { verified: number; problem: number; unverified: number }

export function countKeys(keys: Pick<LlmKeyStatus, "configured" | "auth" | "request">[]): KeyCounts {
  const c = { verified: 0, problem: 0, unverified: 0 };
  for (const k of keys) {
    const h = keyHealth(k);
    if (h === "ok") c.verified++;
    else if (h === "problem") c.problem++;
    else if (h === "unverified") c.unverified++;
  }
  return c;
}

/** "2 chiavi verificate · 1 con problemi · 1 da verificare" (only the non-zero parts). */
export function countsText(c: KeyCounts): string {
  const parts: string[] = [];
  if (c.verified) parts.push(`${c.verified} ${c.verified === 1 ? "chiave verificata" : "chiavi verificate"}`);
  if (c.problem) parts.push(`${c.problem} con problemi`);
  if (c.unverified) parts.push(`${c.unverified} da verificare`);
  return parts.join(" · ");
}

export const formatUsd = (n: number): string =>
  `${n.toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD`;

/** Line about the free verification. tone "ok" | "error" | "muted". */
export function authLine(k: LlmKeyStatus, timeZone?: string): { tone: "ok" | "error" | "muted"; text: string } | null {
  if (!k.configured) return null;
  const a = k.auth ?? null;
  if (!a) return { tone: "muted", text: "Non ancora verificata: premi «Verifica»." };
  const when = formatDateTimeIt(a.at, timeZone);
  if (a.ok) {
    const credit = typeof a.credit_usd === "number" ? ` · credito residuo ${formatUsd(a.credit_usd)}` : "";
    return { tone: "ok", text: `Valida · verificata il ${when}${credit}` };
  }
  return { tone: "error", text: `${a.message}${when ? ` (verifica del ${when})` : ""}` };
}

/** Line about the last real request (null = never tried). */
export function requestLine(k: LlmKeyStatus, timeZone?: string): { tone: "ok" | "error"; text: string } | null {
  const r = k.request ?? null;
  if (!k.configured || !r) return null;
  const when = formatDateTimeIt(r.at, timeZone);
  if (r.ok) return { tone: "ok", text: `Richiesta di prova riuscita${when ? ` · ${when}` : ""}` };
  return { tone: "error", text: `Richiesta di prova non riuscita: ${r.message}${when ? ` (${when})` : ""}` };
}

/** Text warnings (never colour only). The format warning counts only while the key is not accepted: newer keys may use other prefixes. */
export function keyWarnings(k: LlmKeyStatus): string[] {
  if (!k.configured) return [];
  const out: string[] = [];
  if (k.format_ok === false && !k.auth?.ok) out.push(`Questa chiave non sembra di ${k.label}.`);
  const same = k.same_as ?? [];
  if (same.length > 0) out.push(`La stessa chiave è salvata anche per ${same.join(", ")}: ${same.length === 1 ? "una delle due non può essere giusta" : "al massimo una può essere giusta"}.`);
  return out;
}

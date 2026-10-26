import type { IndexConfigData } from "@/api";

// The brand's own accounts (config "own_accounts"): pure helpers for the editor in Collegamenti.

export const MAX_OWN_ACCOUNTS = 20;
export const MAX_ACCOUNT_LENGTH = 60;
export const SUGGESTED_SHOWN = 8;

/** " @VeraLab " -> "veralab": same rule as the server (trim, no leading "@", lower case, inner spaces collapsed) */
export function normalizeAccount(raw: string): string {
  return raw.trim().replace(/^@+/, "").trim().toLowerCase().replace(/\s+/g, " ");
}

/** add one account; the list is returned unchanged with an Italian error when the name is empty, too long, a duplicate or over the limit */
export function addAccount(list: string[], raw: string): { list: string[]; error: string | null } {
  const k = normalizeAccount(raw);
  if (!k) return { list, error: "Scrivi il nome dell'account" };
  if (k.length > MAX_ACCOUNT_LENGTH) return { list, error: `Nome troppo lungo: massimo ${MAX_ACCOUNT_LENGTH} caratteri` };
  if (list.includes(k)) return { list, error: `@${k} è già nell'elenco` };
  if (list.length >= MAX_OWN_ACCOUNTS) return { list, error: `Massimo ${MAX_OWN_ACCOUNTS} account` };
  return { list: [...list, k], error: null };
}

export function removeAccount(list: string[], k: string): string[] {
  return list.filter((x) => x !== k);
}

/** accounts found in the data (payload.owners), most mentions first, without those already in the list */
export function suggestAccounts<T extends { k: string; n: string; c: number }>(owners: T[], list: string[], n = SUGGESTED_SHOWN): T[] {
  const have = new Set(list);
  return [...owners].filter((o) => o.k && !have.has(o.k)).sort((a, b) => b.c - a.c || (a.k < b.k ? -1 : 1)).slice(0, n);
}

/** the PUT replaces the whole config: keep every other key untouched, never mutate the input */
export function buildOwnSavePayload(config: IndexConfigData, list: string[]): IndexConfigData {
  return { ...config, own_accounts: [...list] };
}

/** the list to save: the text typed in the field and not yet added is included (validated like «Aggiungi»);
 *  an invalid text blocks the save with its error so that «Salvato» never hides what the user wrote */
export function withPending(list: string[], draft: string): { list: string[]; error: string | null } {
  const k = normalizeAccount(draft);
  if (!k || list.includes(k)) return { list, error: null };
  const r = addAccount(list, draft);
  return r.error ? { list, error: `Account non aggiunto: ${r.error}` } : r;
}

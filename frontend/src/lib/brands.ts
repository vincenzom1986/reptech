import type { IndexConfigData } from "@/api";

export type TrackedBrand = { name: string; keywords: string[] };

export const MAX_BRANDS = 10;
export const MAX_KEYWORDS = 20;

/** "Eni, eni , Enel,," -> ["Eni", "Enel"] (trimmed, no empties, case-insensitive dedupe) */
export function parseKeywords(csv: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of csv.split(",")) {
    const k = part.trim();
    if (!k || seen.has(k.toLowerCase())) continue;
    seen.add(k.toLowerCase());
    out.push(k);
  }
  return out;
}

export function mergeBrands(current: TrackedBrand[], picked: TrackedBrand[], limit = MAX_BRANDS): { brands: TrackedBrand[]; dropped: number } {
  const brands = [...current];
  const names = new Set(brands.map((b) => b.name.trim().toLowerCase()));
  let dropped = 0;
  for (const p of picked) {
    const key = p.name.trim().toLowerCase();
    if (names.has(key)) continue;
    if (brands.length >= limit) { dropped += 1; continue; }
    names.add(key);
    brands.push(p);
  }
  return { brands, dropped };
}

export function cleanBrands(list: TrackedBrand[]): TrackedBrand[] {
  return list
    .map((b) => ({ name: b.name.trim(), keywords: b.keywords.map((k) => k.trim()).filter(Boolean) }))
    .filter((b) => b.name && b.keywords.length > 0);
}

export function validateBrands(list: TrackedBrand[]): string | null {
  if (list.length > MAX_BRANDS) return `Massimo ${MAX_BRANDS} brand`;
  const names = new Set<string>();
  for (const b of list) {
    const name = b.name.trim();
    const kws = b.keywords.map((k) => k.trim()).filter(Boolean);
    if (!name || kws.length === 0) return "Ogni brand ha bisogno di un nome e di almeno una parola chiave";
    if (kws.length > MAX_KEYWORDS) return `Massimo ${MAX_KEYWORDS} parole chiave per brand`;
    if (names.has(name.toLowerCase())) return `Nomi doppi: «${name}» compare più volte`;
    names.add(name.toLowerCase());
  }
  return null;
}

export type BrandRow = { id: number; name: string; kw: string };

let rowSeq = 0;
/** stable id for a row: survives edits and removals so React keeps focus on the right input */
export const newRowId = (): number => ++rowSeq;

export function toRows(brands: TrackedBrand[]): BrandRow[] {
  return brands.map((b) => ({ id: newRowId(), name: b.name, kw: b.keywords.join(", ") }));
}

export function toBrands(rows: { name: string; kw: string }[]): TrackedBrand[] {
  return rows.map((r) => ({ name: r.name, keywords: parseKeywords(r.kw) }));
}

/** the PUT replaces the whole config: keep every other key untouched, never mutate the input */
export function buildSavePayload(config: IndexConfigData, rows: { name: string; kw: string }[]): IndexConfigData {
  return { ...config, tracked_brands: cleanBrands(toBrands(rows)) };
}

/** rows where both name and keywords are empty are just an unused «Aggiungi brand»: drop them; half-filled rows stay so validation reports them */
export function dropBlankRows<T extends { name: string; kw: string }>(rows: T[]): T[] {
  return rows.filter((r) => r.name.trim() !== "" || parseKeywords(r.kw).length > 0);
}

export type DiscoveredMerge = {
  brands: TrackedBrand[];
  added: string[];
  /** names already in the list (case-insensitive) or ticked twice */
  duplicates: string[];
  /** beyond the limit of MAX_BRANDS */
  overLimit: string[];
  /** proposals left with no usable keyword */
  empty: string[];
  /** brands whose keywords were cut to MAX_KEYWORDS */
  trimmed: string[];
};

/** «Suggerisci dai dati»: add the ticked proposals to the editor rows (nothing is saved), respecting the editor limits */
export function mergeDiscovered(current: TrackedBrand[], picked: TrackedBrand[], limit = MAX_BRANDS): DiscoveredMerge {
  const out: DiscoveredMerge = { brands: [...current], added: [], duplicates: [], overLimit: [], empty: [], trimmed: [] };
  const names = new Set(current.map((b) => b.name.trim().toLowerCase()).filter(Boolean));
  for (const p of picked) {
    const name = p.name.trim();
    const kws = parseKeywords(p.keywords.join(","));
    if (!name || kws.length === 0) { out.empty.push(name || "senza nome"); continue; }
    if (names.has(name.toLowerCase())) { out.duplicates.push(name); continue; }
    if (out.brands.length >= limit) { out.overLimit.push(name); continue; }
    if (kws.length > MAX_KEYWORDS) out.trimmed.push(name);
    names.add(name.toLowerCase());
    out.brands.push({ name, keywords: kws.slice(0, MAX_KEYWORDS) });
    out.added.push(name);
  }
  return out;
}

const quoteList = (xs: string[]) => xs.map((x) => `«${x}»`).join(", ");

/** Italian summary of mergeDiscovered, announced with role=status */
export function discoveredMergeText(m: DiscoveredMerge): string {
  const parts = [m.added.length > 0
    ? `Aggiunt${m.added.length === 1 ? "o 1 brand" : `i ${m.added.length} brand`} all'elenco: premi «Salva» per tenerl${m.added.length === 1 ? "o" : "i"}.`
    : "Nessun brand aggiunto."];
  if (m.duplicates.length) parts.push(`Già presenti: ${quoteList(m.duplicates)}.`);
  if (m.overLimit.length) parts.push(`Oltre il limite di ${MAX_BRANDS} brand, non aggiunti: ${quoteList(m.overLimit)}.`);
  if (m.empty.length) parts.push(`Senza parole chiave, non aggiunti: ${quoteList(m.empty)}.`);
  if (m.trimmed.length) parts.push(`Tenute solo le prime ${MAX_KEYWORDS} parole chiave per: ${quoteList(m.trimmed)}.`);
  return parts.join(" ");
}

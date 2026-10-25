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

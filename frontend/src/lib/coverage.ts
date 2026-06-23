export const RECOMMENDED_FIELDS: { field: string; label: string }[] = [
  { field: "published_at", label: "data" },
  { field: "text", label: "testo" },
  { field: "channel", label: "canale" },
  { field: "author_handle", label: "autore" },
  { field: "sentiment", label: "sentiment" },
];

export function fieldCoverage(mapping: Record<string, string>): { field: string; label: string; covered: boolean }[] {
  const mapped = new Set(Object.values(mapping));
  return RECOMMENDED_FIELDS.map((f) => ({ ...f, covered: mapped.has(f.field) }));
}

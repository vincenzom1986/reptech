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

export function reviewHintText(missingLabels: string[]): string {
  const n = missingLabels.length;
  if (n === 0) return "";
  const list = missingLabels.join(", ");
  if (n === 1) {
    return `Manca 1 campo chiave: ${list}. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
  }
  return `Mancano ${n} campi chiave: ${list}. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
}

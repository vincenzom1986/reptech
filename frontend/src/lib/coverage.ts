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

export function reviewHintText(
  missingLabels: string[],
  opts?: { urlMapped?: boolean },
): string {
  const n = missingLabels.length;
  if (n === 0) return "";
  const list = missingLabels.join(", ");
  const base =
    n === 1
      ? `Manca 1 campo chiave: ${list}. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`
      : `Mancano ${n} campi chiave: ${list}. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;

  // Canale e sentiment sono gli unici campi chiave recuperabili DOPO l'import:
  // senza dirlo, i JSON Apify (niente canale né sentiment) sembrano rotti e non lo sono.
  const notes: string[] = [];
  if (missingLabels.includes("canale") && opts?.urlMapped) {
    // Solo se l'URL è mappato: la deduzione è per-riga e copre i domini riconosciuti.
    notes.push("Il canale viene dedotto dall'URL, dove il dominio è riconosciuto.");
  }
  if (missingLabels.includes("sentiment")) {
    notes.push('Il sentiment puoi calcolarlo dopo l\'import, da Dati → "Calcola sentiment mancante".');
  }
  return notes.length ? `${base} ${notes.join(" ")}` : base;
}

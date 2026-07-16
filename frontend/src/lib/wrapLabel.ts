/**
 * Spezza un'etichetta lunga in al massimo `maxLines` righe da ~`maxChars`
 * caratteri, troncando con "…" solo se il testo eccede davvero lo spazio.
 * Serve a far entrare i nomi dei temi (spesso lunghi, es. "Cooperazione
 * internazionale doganale") dentro le bolle o sotto di esse.
 *
 * Greedy per parole: riempie una riga finché ci sta, poi va a capo. Sull'ultima
 * riga consentita continua ad accumulare e, se resta altro, tronca con l'ellissi.
 */
export function wrapLabel(text: string, maxChars: number, maxLines = 2): string[] {
  const clean = (text || "").trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];

  const words = clean.split(/\s+/);
  const lines: string[] = [];
  let line = "";
  for (const w of words) {
    const candidate = line ? `${line} ${w}` : w;
    if (candidate.length <= maxChars) {
      line = candidate;                       // ci sta: accumula
    } else if (lines.length < maxLines - 1) {
      if (line) lines.push(line);             // ho ancora righe: vai a capo
      line = w;
    } else {
      line = candidate;                       // ultima riga piena: accumula e tronca dopo
      break;
    }
  }
  lines.push(line);
  // Tronca ogni riga più lunga di maxChars (ultima riga sovraccarica o parola singola enorme).
  return lines.slice(0, maxLines).map((l) => (l.length > maxChars ? `${l.slice(0, maxChars - 1).trimEnd()}…` : l));
}

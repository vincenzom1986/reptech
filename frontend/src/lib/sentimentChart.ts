import type { SentimentWeekPoint } from "@/api";

/**
 * Altezza (coordinate asse Y) su cui posare il marcatore di una settimana nel
 * grafico "Sentiment nel tempo", così che stia sulla linea della SUA serie.
 *
 * Il grafico è uno stacked area con ordine positive → neutral → negative: la
 * linea (tratto superiore) di ogni serie sta al CUMULATIVO fino a quella serie
 * inclusa, non al valore grezzo.
 *   - "positive" è la serie in basso  → la sua linea sta a `positive`
 *   - "negative" è la serie in cima   → la sua linea sta al totale (pos+neu+neg)
 *
 * Così il dot verde poggia sul trend verde (basso) e il dot rosso sul trend
 * rosso = inviluppo (alto): ognuno cavalca la propria linea colorata. Settimana
 * assente → 0 (marcatore a terra, mai NaN).
 */
export function stackedLineY(
  data: SentimentWeekPoint[],
  weekStart: string,
  series: "positive" | "negative",
): number {
  const p = data.find((d) => d.week_start === weekStart);
  if (!p) return 0;
  return series === "positive" ? p.positive : p.positive + p.neutral + p.negative;
}

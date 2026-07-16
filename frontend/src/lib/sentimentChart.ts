import type { SentimentWeekPoint } from "@/api";

/**
 * Altezza (in coordinate asse Y) su cui posare il marcatore di una settimana
 * nel grafico "Sentiment nel tempo".
 *
 * Il grafico è uno stacked area (positive → neutral → negative): la linea
 * visibile di ogni serie sta al CUMULATIVO, non al valore grezzo. Un dot
 * piazzato al valore grezzo dei negativi galleggia (il conteggio dei negativi
 * è lo SPESSORE della fascia rossa, non l'altezza di una linea). Posare il
 * marcatore sul totale = inviluppo superiore lo fa cavalcare il trend, con la
 * X che marca la settimana e il colore/la card che dicono la polarità.
 */
export function stackedTotalAt(data: SentimentWeekPoint[], weekStart: string): number {
  const p = data.find((d) => d.week_start === weekStart);
  return p ? p.positive + p.neutral + p.negative : 0;
}

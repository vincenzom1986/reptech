/** Nome del file principale dell'app: cambia a ogni rilascio, quindi fa da numero di versione. */
export function entryScript(html: string): string | null {
  return html.match(/\/assets\/index-[\w-]+\.js/)?.[0] ?? null;
}

/** True solo se entrambe le versioni si leggono e sono diverse (in sviluppo il file non ha questo nome). */
export function isOutdated(current: string | null, served: string | null): boolean {
  return current !== null && served !== null && current !== served;
}

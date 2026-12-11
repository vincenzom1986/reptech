/** Navigazione con scheda preselezionata fra sezioni (es. Valutazione su dataset → Impostazioni › IA):
 *  chi naviga lascia l'intento, la sezione di arrivo lo legge una volta sola all'apertura. */
const intents = new Map<string, string>();

export function setNavIntent(section: string, tab: string): void {
  intents.set(section, tab);
}

export function takeNavIntent(section: string): string | undefined {
  const t = intents.get(section);
  intents.delete(section);
  return t;
}

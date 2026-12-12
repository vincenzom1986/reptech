/** Navigazione con scheda preselezionata fra sezioni (es. Classificazione testi → Modelli AI):
 *  chi naviga lascia l'intento, la sezione di arrivo lo legge una volta sola all'apertura. */
const intents = new Map<string, string>();

export function setNavIntent(section: string, tab: string): void {
  intents.set(section, tab);
}

/** Legge l'intento senza consumarlo: da usare negli inizializzatori di useState, che StrictMode esegue due volte.
 *  Lo si consuma poi con `takeNavIntent` in un effetto. */
export function peekNavIntent(section: string): string | undefined {
  return intents.get(section);
}

export function takeNavIntent(section: string): string | undefined {
  const t = intents.get(section);
  intents.delete(section);
  return t;
}

import { useEffect, useState } from "react";

export interface Branding { name: string; tagline: string }
export const DEFAULT_BRANDING: Branding = { name: "Research.Insight", tagline: "social & web listening" };

/** "Research.Insight" → ["Research", ".Insight"] (la seconda parte prende il colore d'accento); senza punto → [nome, ""]. */
export function splitBrand(name: string): [string, string] {
  const i = name.indexOf(".");
  return i > 0 && i < name.length - 1 ? [name.slice(0, i), name.slice(i)] : [name, ""];
}

let cached: Promise<Branding> | null = null;

/** Nome e sottotitolo del prodotto da `GET /branding` (una sola richiesta per sessione; in errore il default). */
export function loadBranding(): Promise<Branding> {
  cached ??= fetch("/api/branding")
    .then((r) => (r.ok ? r.json() : DEFAULT_BRANDING))
    .then((b) => ({ name: b?.name || DEFAULT_BRANDING.name, tagline: b?.tagline ?? DEFAULT_BRANDING.tagline }))
    .catch(() => DEFAULT_BRANDING);
  return cached;
}

export function useBranding(): Branding {
  const [b, setB] = useState<Branding>(DEFAULT_BRANDING);
  useEffect(() => {
    let alive = true;
    loadBranding().then((x) => {
      if (!alive) return;
      setB(x);
      document.title = x.name;
    });
    return () => { alive = false; };
  }, []);
  return b;
}

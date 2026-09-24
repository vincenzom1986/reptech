import type { SentimentClass } from "@/api";

/** Durata in minuti → "45 min" | "2 h 5 min" | "1 g 3 h". */
export function formatMinutes(min: number | null | undefined): string {
  if (min === null || min === undefined || Number.isNaN(min)) return "—";
  const m = Math.round(min);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} g ${h % 24} h` : `${d} g`;
}

export function formatPct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${v.toLocaleString("it-IT", { maximumFractionDigits: 1 })}%`;
}

export function formatScore(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : v.toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Colori delle 5 classi (token --neg/--neu/--pos, intensità per le classi "fortemente"). */
export const SENTIMENT_COLORS: Record<SentimentClass, string> = {
  "fortemente negativo": "hsl(var(--neg))",
  negativo: "hsl(var(--neg) / 0.55)",
  neutro: "hsl(var(--neu))",
  positivo: "hsl(var(--pos) / 0.55)",
  "fortemente positivo": "hsl(var(--pos))",
};

export const SENTIMENT_SHORT: Record<SentimentClass, string> = {
  "fortemente negativo": "Molto neg.", negativo: "Negativo", neutro: "Neutro", positivo: "Positivo",
  "fortemente positivo": "Molto pos.",
};

// Nomi dei topic dal Dizionario Tematico (impostati dalla barra filtri al caricamento dei meta)
let TOPIC_NAMES: Record<string, string> = {};
export function setTopicNames(names: Record<string, string> | undefined): void {
  TOPIC_NAMES = names ?? {};
}

export function topicLabel(t: string | null | undefined): string {
  if (!t || t === "__none__") return "Nessun topic";
  return TOPIC_NAMES[t] ?? t.replace(/_/g, " ");
}

export const MATCH_METHOD_LABEL: Record<string, string> = {
  metadata: "dai metadati del thread", heuristic: "stimata (risposta entro 7 gg che cita l'utente)", none: "nessuna risposta",
};

/** "2026-05" → "mag 2026"; "2026" resta "2026". */
export function periodLabel(p: string): string {
  if (p.length === 4) return p;
  const [y, m] = p.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("it-IT", { month: "short", year: "numeric" });
}

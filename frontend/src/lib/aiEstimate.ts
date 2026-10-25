import type { AiEstimate, AnalyticsFilters } from "@/api";
import { formatInt } from "@/lib/formatNumber";

/** Every feature key the backend records in the usage ledger (ai_context(...) + the key test), in Italian. */
export const AI_FEATURE_LABELS: Record<string, string> = {
  mapping: "Mappatura colonne",
  themes: "Temi",
  insight: "Sintesi",
  ask: "Chiedi ai dati",
  peak_summary: "Cosa si dice",
  sentiment: "Sentiment",
  sentiment_student: "Sentiment (maestro e allievo)",
  age_refine: "Età (AI)",
  brand_suggest: "Suggerimento brand",
  reptech_model_run: "RepTech: esegui modello",
  reptech_monitor: "RepTech: monitoraggio",
  key_test: "Prova chiave",
};

/** The features POST /projects/{id}/ai/estimate knows (all of them but the key test, which has no project). */
export const ESTIMABLE_FEATURES = [
  "mapping", "themes", "insight", "ask", "peak_summary", "sentiment", "sentiment_student", "age_refine", "brand_suggest",
  "reptech_model_run", "reptech_monitor",
] as const;
export type AiFeature = (typeof ESTIMABLE_FEATURES)[number];

export const featureLabel = (key: string): string => AI_FEATURE_LABELS[key] ?? key;

/** Euro with 2 decimals; 4 under one cent so a tiny cost never reads as 0. */
export function formatEur(n: number): string {
  if (n > 0 && n < 0.00005) return "< 0,0001 €";
  const digits = n > 0 && n < 0.01 ? 4 : 2;
  return `${n.toLocaleString("it-IT", { minimumFractionDigits: digits, maximumFractionDigits: digits })} €`;
}

/** "≈ 3 chiamate · ≈ 12.400 token · ≈ 0,04 € (stima)". No price: tokens only, never "0 €". */
export function formatEstimate(e: AiEstimate): string {
  if (e.calls === 0) return "Nessuna chiamata AI necessaria: non verrà speso nulla.";
  const calls = `≈ ${formatInt(e.calls)} ${e.calls === 1 ? "chiamata" : "chiamate"}`;
  const tokens = `≈ ${formatInt(e.tokens_in + e.tokens_out_max)} token`;
  const kind = e.approx ? "stima prudente" : "stima";
  if (!e.priced || e.cost_eur === null) {
    return `${calls} · ${tokens} · costo non stimabile (manca il prezzo del modello)${e.approx ? " · stima prudente" : ""}`;
  }
  return `${calls} · ${tokens} · ≈ ${formatEur(e.cost_eur)} (${kind})`;
}

/** Warning shown when this action would take the month over the cap (null otherwise). */
export function capWarningText(e: AiEstimate): string | null {
  if (!e.cap_warning || e.cap_eur === null) return null;
  const after = e.spent_month_eur + (e.priced && e.cost_eur !== null ? e.cost_eur : 0);
  return `Supererai il tetto mensile (${formatEur(after)} su ${formatEur(e.cap_eur)})`;
}

/** The filters the real call sends, as estimate params (only the ones that are set). */
export function filterParams(f: AnalyticsFilters): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  if (f.from) out.from = f.from;
  if (f.to) out.to = f.to;
  if (f.channel) out.channel = f.channel;
  if (f.brand) out.brand = f.brand;
  if (f.exclude_spam === false) out.exclude_spam = false;
  if (f.exclude_duplicates === false) out.exclude_duplicates = false;
  return out;
}

/** from/to/channel only: what `generateInsight` sends. */
export function rangeParams(f: AnalyticsFilters): Record<string, unknown> {
  const { from, to, channel } = filterParams(f);
  const out: Record<string, unknown> = {};
  if (from) out.from = from;
  if (to) out.to = to;
  if (channel) out.channel = channel;
  return out;
}

/** Number for an input field: Italian comma, NO thousands grouping, so it parses back to the same value. */
export function formatInputNumber(n: number): string {
  return n.toLocaleString("it-IT", { useGrouping: false, maximumFractionDigits: 10 });
}

/** Why a typed euro amount is not accepted (null = fine or empty). "1.500" is ambiguous: refused, never read as 1,5. */
export function euroInputProblem(raw: string): string | null {
  const t = raw.trim();
  if (t === "") return null;
  if (/^\d+\.\d{3}$/.test(t)) return "Usa la virgola per i decimali";
  if (!/^\d+([.,]\d+)?$/.test(t)) return "Inserisci un numero valido (es. 12,50), senza separatore delle migliaia.";
  return null;
}

/** A euro amount typed by the owner: "" -> null (none), "12,5" / "0.5" -> number, invalid or ambiguous -> undefined. */
export function parseEuroInput(raw: string): number | null | undefined {
  const t = raw.trim();
  if (t === "") return null;
  if (euroInputProblem(t)) return undefined;
  const n = Number(t.replace(",", "."));
  return Number.isFinite(n) && n >= 0 ? n : undefined;
}

/** Message for a price field (same 0..1000 bounds as the server, which stays the authority); null = valid. */
export function priceProblem(raw: string): string | null {
  if (raw.trim() === "") return "Compila il prezzo con un numero (es. 0,30).";
  const bad = euroInputProblem(raw);
  if (bad) return bad;
  const n = parseEuroInput(raw);
  if (typeof n !== "number") return "Inserisci un numero valido (es. 12,50), senza separatore delle migliaia.";
  return n > 1000 ? "Il prezzo deve essere tra 0 e 1000 € per milione di token." : null;
}

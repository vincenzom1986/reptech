import type { AiPrice } from "@/api";
import { formatInputNumber, parseEuroInput, priceProblem } from "@/lib/aiEstimate";

export type PriceDrafts = Record<string, { input?: string; output?: string }>;

const RATE_KEY = "ri.ai.usdEurRate";

/** "0,92" -> 0.92; empty, ambiguous, zero or absurd (> 10) -> null. */
export function parseRate(raw: string): number | null {
  const n = parseEuroInput(raw);
  return typeof n === "number" && n > 0 && n <= 10 ? n : null;
}

/** USD per million tokens -> EUR, 4 decimals. */
export function usdToEur(usd: number, rate: number): number {
  return Math.round(usd * rate * 10000) / 10000;
}

const hasList = (p: AiPrice) => typeof p.list_input_usd_per_mtok === "number" && typeof p.list_output_usd_per_mtok === "number";
const hasSaved = (p: AiPrice) => p.input_eur_per_mtok !== null;

/** Rows the "prefill" button touches: no saved price and a known list price. */
export function prefillableRows(prices: AiPrice[]): AiPrice[] {
  return prices.filter((p) => !hasSaved(p) && hasList(p));
}

/** Fills ONLY the empty drafts of the prefillable rows (what the owner already typed stays). Nothing is saved. */
export function prefillDrafts(prices: AiPrice[], drafts: PriceDrafts, rate: number): PriceDrafts {
  const out: PriceDrafts = { ...drafts };
  for (const p of prefillableRows(prices)) {
    const d = { ...out[p.model] };
    if (!d.input?.trim()) d.input = formatInputNumber(usdToEur(p.list_input_usd_per_mtok as number, rate));
    if (!d.output?.trim()) d.output = formatInputNumber(usdToEur(p.list_output_usd_per_mtok as number, rate));
    out[p.model] = d;
  }
  return out;
}

/** Drafts ready to be saved in one go: both fields valid (a draft or the saved value) and something changed. */
export function draftsToSave(prices: AiPrice[], drafts: PriceDrafts): { model: string; input: number; output: number }[] {
  const out: { model: string; input: number; output: number }[] = [];
  for (const p of prices) {
    const d = drafts[p.model];
    if (!d || (d.input === undefined && d.output === undefined)) continue;
    const rawIn = d.input ?? (p.input_eur_per_mtok === null ? "" : formatInputNumber(p.input_eur_per_mtok));
    const rawOut = d.output ?? (p.output_eur_per_mtok === null ? "" : formatInputNumber(p.output_eur_per_mtok));
    if (priceProblem(rawIn) || priceProblem(rawOut)) continue;
    const input = parseEuroInput(rawIn) as number, output = parseEuroInput(rawOut) as number;
    if (input === p.input_eur_per_mtok && output === p.output_eur_per_mtok) continue;
    out.push({ model: p.model, input, output });
  }
  return out;
}

/** "3 / 15" (USD per million tokens, in / out), "—" when the catalog does not know the model. */
export function listPriceText(p: AiPrice): string {
  if (!hasList(p)) return "—";
  const f = (n: number) => n.toLocaleString("it-IT", { maximumFractionDigits: 4 });
  return `${f(p.list_input_usd_per_mtok as number)} / ${f(p.list_output_usd_per_mtok as number)}`;
}

export function loadRate(): string {
  try { return localStorage.getItem(RATE_KEY) ?? ""; } catch { return ""; }
}

export function storeRate(raw: string): void {
  try { localStorage.setItem(RATE_KEY, raw); } catch { /* private window or blocked storage: the field just is not remembered */ }
}

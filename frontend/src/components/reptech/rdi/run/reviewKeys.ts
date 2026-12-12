import type { RdiCase, RdiSentimentEvidence, RdiTask, RdiValue } from "@/api";
import { pct } from "./format";

export const SENTIMENT_KEYS: Record<string, string> = { "1": "negativo", "2": "neutro", "3": "positivo" };
export const MAX_TOPICS = 5;

export type KeyAction =
  | { type: "set"; value: RdiValue }        // sentiment 1/2/3, topic modeling «-»
  | { type: "toggle" }                       // spazio: topic evidenziato (topic) o scelta evidenziata (topic modeling)
  | { type: "move"; delta: 1 | -1 }          // frecce: evidenziazione (topic, topic modeling)
  | { type: "case"; delta: 1 | -1 }          // frecce: caso precedente/successivo (sentiment)
  | { type: "confirm" } | { type: "skip" };

/** Tasto → azione della revisione; null = lasciare il tasto al browser.
 *  Il chiamante (handler di `keydown`) deve passare:
 *  - `inText`: il fuoco è in un campo di testo (la motivazione, input su una riga): vale solo Invio = conferma;
 *  - `mod`: Ctrl/Cmd/Alt premuti;
 *  - `composing`: `e.isComposing || e.key === "Process"` (composizione IME in corso): nessun tasto vale;
 *  - `onControl`: il fuoco è su un controllo interattivo (button, a, select, `[role=option]`, `[role=checkbox]`,
 *    `[role=radio]`, `[role=tab]`…): Invio e spazio restano al controllo, gli altri tasti valgono. */
export function keyAction(task: RdiTask, key: string,
  o: { inText: boolean; mod?: boolean; composing?: boolean; onControl?: boolean }): KeyAction | null {
  if (o.mod || o.composing) return null;
  if (o.onControl && (key === "Enter" || key === " ")) return null;
  if (key === "Enter") return { type: "confirm" };
  if (o.inText) return null;
  if (key === "s" || key === "S") return { type: "skip" };
  const arrow = key === "ArrowDown" ? 1 : key === "ArrowUp" ? -1 : 0;
  if (task === "sentiment") {
    if (SENTIMENT_KEYS[key]) return { type: "set", value: SENTIMENT_KEYS[key] };
    return arrow ? { type: "case", delta: arrow } : null;
  }
  if (arrow) return { type: "move", delta: arrow };
  if (key === " ") return { type: "toggle" };
  if (task === "topic_modeling" && key === "-") return { type: "set", value: -1 };
  return null;
}

export function toggleTopic(current: string[], topic: string, max = MAX_TOPICS): string[] {
  if (current.includes(topic)) return current.filter((t) => t !== topic);
  return current.length >= max ? current : [...current, topic];
}

export type Filter = "todo" | "disagreement" | "reviewed";
export const FILTER_LABEL: Record<Filter, string> = { todo: "Da rivedere", disagreement: "Disaccordo", reviewed: "Rivisti" };
export function filterCases(cases: RdiCase[], f: Filter): RdiCase[] {
  if (f === "todo") return cases.filter((c) => !c.decision);
  if (f === "reviewed") return cases.filter((c) => !!c.decision);
  return cases.filter((c) => c.disagreement);
}
export function nextCase(cases: RdiCase[], current: string | null, delta: 1 | -1): string | null {
  if (!cases.length) return null;
  const i = cases.findIndex((c) => c.post_id === current);
  if (i < 0) return cases[0].post_id;
  return cases[Math.min(cases.length - 1, Math.max(0, i + delta))].post_id;
}
/** Dopo una conferma: il primo caso non ancora rivisto dopo quello corrente (poi dall'inizio); null se finiti. */
export function afterConfirm(cases: RdiCase[], current: string): string | null {
  const i = cases.findIndex((c) => c.post_id === current);
  const order = [...cases.slice(i + 1), ...cases.slice(0, Math.max(0, i))];
  return order.find((c) => !c.decision && c.post_id !== current)?.post_id ?? null;
}

/** Tasto della classe di sentiment (1/2/3), indipendente dall'ordine in cui il server manda le opzioni. */
export function sentimentKeyOf(value: string | number): string | null {
  return Object.entries(SENTIMENT_KEYS).find(([, v]) => v === value)?.[0] ?? null;
}
/** Misura breve in elenco: per il sentiment la confidenza del modello locale (come nell'anteprima), altrove l'incertezza. */
export function caseMetric(task: RdiTask, c: RdiCase): string {
  const p = task === "sentiment" ? (c.evidence as RdiSentimentEvidence).local?.probability : null;
  return p != null ? `confidenza ${pct(p)}` : `incertezza ${pct(c.uncertainty)}`;
}
/** Riga sotto il titolo del caso: misura, margine (sentiment, in punti percentuali) e motivi della segnalazione. */
export function caseMeta(task: RdiTask, c: RdiCase): string {
  const m = caseMetric(task, c);
  const margin = task === "sentiment" ? (c.evidence as RdiSentimentEvidence).margin : null;
  const parts = [m.charAt(0).toUpperCase() + m.slice(1), margin != null ? `margine ${Math.round(margin * 100)} punti` : "",
    c.reasons.length ? `motivi: ${c.reasons.join(", ")}` : ""];
  return parts.filter(Boolean).join(" · ");
}

/** Ciò che serve di un `KeyboardEvent` (così la funzione si prova senza DOM). */
export interface KeyEventLike {
  key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; isComposing: boolean;
  target: { tagName: string; type?: string; isContentEditable?: boolean; getAttribute?: (name: string) => string | null } | null;
}
/** Input che non sono campi di testo: sono controlli (Invio e spazio restano a loro). */
const CONTROL_INPUTS = ["checkbox", "radio", "button", "submit", "reset", "range", "color", "file", "image"];
const CONTROL_ROLES = ["button", "link", "option", "checkbox", "radio", "tab", "menuitem", "switch", "slider"];

/** Tasto → azione della revisione, ricavando dal bersaglio tutti gli input di `keyAction`
 *  (campo di testo, controllo interattivo, composizione IME, modificatori). Le frecce su radio e select
 *  restano al browser, che con quelle cambia la scelta. */
export function reviewKey(task: RdiTask, e: KeyEventLike): KeyAction | null {
  const t = e.target;
  const tag = t?.tagName.toUpperCase() ?? "";
  const type = (t?.type ?? "").toLowerCase();
  const role = t?.getAttribute?.("role") ?? "";
  const inText = tag === "TEXTAREA" || !!t?.isContentEditable || (tag === "INPUT" && !CONTROL_INPUTS.includes(type));
  const onControl = ["BUTTON", "A", "SUMMARY", "SELECT"].includes(tag) || (tag === "INPUT" && CONTROL_INPUTS.includes(type))
    || CONTROL_ROLES.includes(role);
  const nativeArrows = tag === "SELECT" || (tag === "INPUT" && (type === "radio" || type === "range"));
  if (nativeArrows && e.key.startsWith("Arrow")) return null;
  return keyAction(task, e.key, { inText, mod: e.ctrlKey || e.metaKey || e.altKey,
    composing: e.isComposing || e.key === "Process", onControl });
}

export interface ReviewKeyState { value: RdiValue; highlight: number; selected: string | null }
/** Effetto di un'azione da tastiera sullo stato del passo; `run` = conferma o salto da eseguire. */
export function reduceKey(a: KeyAction, s: ReviewKeyState,
  ctx: { task: RdiTask; options: { value: string | number }[]; cases: RdiCase[]; filter: Filter }): ReviewKeyState & { run?: "confirm" | "skip" } {
  switch (a.type) {
    case "set": return { ...s, value: a.value };
    case "toggle": {
      const o = ctx.options[s.highlight];
      if (!o) return s;
      return { ...s, value: ctx.task === "topic" ? toggleTopic(Array.isArray(s.value) ? s.value : [], String(o.value)) : o.value };
    }
    case "move": return { ...s, highlight: Math.min(Math.max(0, ctx.options.length - 1), Math.max(0, s.highlight + a.delta)) };
    case "case": return { ...s, selected: nextCase(filterCases(ctx.cases, ctx.filter), s.selected, a.delta) };
    case "confirm": return { ...s, run: "confirm" };
    case "skip": return { ...s, run: "skip" };
  }
}

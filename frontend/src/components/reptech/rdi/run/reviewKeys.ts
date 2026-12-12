import type { RdiCase, RdiOption, RdiSentimentEvidence, RdiTask, RdiValue } from "@/api";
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
/** La selezione è per `index` (posizione nel test, unica): gli id dei post possono ripetersi.
 *  `post_id` serve solo alle chiamate di salvataggio e ripristino. */
export function nextCase(cases: RdiCase[], current: number | null, delta: 1 | -1): number | null {
  if (!cases.length) return null;
  const i = cases.findIndex((c) => c.index === current);
  if (i < 0) return cases[0].index;
  return cases[Math.min(cases.length - 1, Math.max(0, i + delta))].index;
}
/** Dopo una conferma: il primo caso non ancora rivisto dopo quello corrente (poi dall'inizio); null se finiti. */
export function afterConfirm(cases: RdiCase[], current: number): number | null {
  const i = cases.findIndex((c) => c.index === current);
  const order = [...cases.slice(i + 1), ...cases.slice(0, Math.max(0, i))];
  return order.find((c) => !c.decision && c.index !== current)?.index ?? null;
}

// --- topic: chiusura parent_is_a (come Taxonomy.close del backend) -----------------------------

const byName = (options: RdiOption[]) => new Map(options.map((o) => [String(o.value), o]));
/** Genitori da aggiungere per propagazione, risalendo finché la catena propaga (come `required_ancestors`). */
export function requiredAncestors(options: RdiOption[], name: string): string[] {
  const m = byName(options);
  const out: string[] = [];
  let cur = m.get(name);
  while (cur && cur.propagate && cur.parent && !out.includes(cur.parent)) {
    out.push(cur.parent);
    cur = m.get(cur.parent);
  }
  return out;
}
/** Topic scelti più i genitori obbligatori, senza duplicati, nell'ordine della tassonomia. */
export function closeTopics(options: RdiOption[], labels: string[]): string[] {
  const chosen = new Set<string>();
  for (const l of labels) { chosen.add(l); requiredAncestors(options, l).forEach((a) => chosen.add(a)); }
  const order = options.map((o) => String(o.value));
  return [...order.filter((n) => chosen.has(n)), ...[...chosen].filter((n) => !order.includes(n))];
}
/** Chi, fra i topic scelti, rende obbligatorio `name` (vuoto se nessuno). */
const requiredBy = (options: RdiOption[], value: string[], name: string) =>
  value.filter((v) => v !== name && requiredAncestors(options, v).includes(name));

/** Attiva/disattiva un topic su un valore già chiuso: aggiunge i genitori, non toglie un genitore richiesto,
 *  non supera il limite contando i genitori (il server risponderebbe 422). */
export function toggleClosed(options: RdiOption[], value: string[], topic: string, max = MAX_TOPICS): string[] {
  if (value.includes(topic)) return requiredBy(options, value, topic).length ? value : value.filter((t) => t !== topic);
  const next = closeTopics(options, [...value, topic]);
  return next.length > max ? value : next;
}

export interface TopicRow {
  value: string; label: string; child: boolean; checked: boolean;
  /** Spuntato perché un topic scelto lo rende obbligatorio: non si toglie. */
  locked: boolean; disabled: boolean;
  /** Perché la casella è bloccata o disattivata. */
  reason: string | null;
  /** Dove sta nella tassonomia e cosa aggiunge. */
  hint: string | null;
}
export function topicRows(options: RdiOption[], value: string[], max = MAX_TOPICS): TopicRow[] {
  return options.map((o) => {
    const v = String(o.value);
    const checked = value.includes(v);
    const by = checked ? requiredBy(options, value, v) : [];
    const locked = by.length > 0;
    let reason: string | null = locked ? `aggiunto perché c'è ${by[0]}` : null;
    let disabled = locked;
    if (!checked) {
      const next = closeTopics(options, [...value, v]);
      if (next.length > max) {
        disabled = true;
        const extra = next.filter((n) => n !== v && !value.includes(n));
        reason = extra.length ? `Con i topic padre obbligatori (${extra.join(", ")}) si supererebbero i ${max} topic`
          : `Massimo ${max} topic: togline uno per sceglierne un altro`;
      }
    }
    const anc = requiredAncestors(options, v);
    const hint = o.parent ? `sotto ${o.parent}${anc.length ? ` · sceglierlo aggiunge anche ${anc.join(" e ")}` : ""}` : null;
    return { value: v, label: o.label, child: !!o.parent, checked, locked, disabled, reason, hint };
  });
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
  key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; isComposing: boolean; repeat: boolean; keyCode: number;
  target: { tagName: string; type?: string; id?: string; isContentEditable?: boolean; getAttribute?: (name: string) => string | null;
    closest?: (selector: string) => unknown } | null;
}
/** Id del campo motivazione: l'unico campo di testo da cui Invio conferma. */
export const NOTE_ID = "rdi-review-note";
/** Input che non sono campi di testo: sono controlli (Invio e spazio restano a loro). */
const CONTROL_INPUTS = ["checkbox", "radio", "button", "submit", "reset", "range", "color", "file", "image"];
const CONTROL_ROLES = ["button", "link", "option", "checkbox", "radio", "tab", "menuitem", "switch", "slider"];

/** Tasto → azione della revisione, ricavando dal bersaglio tutti gli input di `keyAction`
 *  (campo di testo, controllo interattivo, composizione IME, modificatori). Le frecce su radio e select
 *  restano al browser, che con quelle cambia la scelta. */
export function reviewKey(task: RdiTask, e: KeyEventLike): KeyAction | null {
  const t = e.target;
  // Solo dentro il passo (contenitore `[data-rdi-review]`) e mai dentro un dialogo aperto sopra.
  if (!t?.closest?.("[data-rdi-review]") || t.closest('[aria-modal="true"]')) return null;
  if (e.key === "Enter" && e.repeat) return null;
  const tag = t?.tagName.toUpperCase() ?? "";
  const type = (t?.type ?? "").toLowerCase();
  const role = t?.getAttribute?.("role") ?? "";
  const inText = tag === "TEXTAREA" || !!t?.isContentEditable || (tag === "INPUT" && !CONTROL_INPUTS.includes(type));
  // Su caselle e radio Invio non ha un'azione nativa: lì conferma la decisione (Spazio resta al browser).
  const enterOnChoice = e.key === "Enter" && tag === "INPUT" && (type === "checkbox" || type === "radio");
  const onControl = !enterOnChoice && (["BUTTON", "A", "SUMMARY", "SELECT"].includes(tag)
    || (tag === "INPUT" && CONTROL_INPUTS.includes(type)) || CONTROL_ROLES.includes(role));
  const nativeArrows = tag === "SELECT" || (tag === "INPUT" && (type === "radio" || type === "range"));
  if (nativeArrows && e.key.startsWith("Arrow")) return null;
  // Invio da un campo di testo conferma solo dalla motivazione (input su una riga), mai da una textarea.
  if (e.key === "Enter" && inText && !(tag === "INPUT" && t?.id === NOTE_ID)) return null;
  return keyAction(task, e.key, { inText, mod: e.ctrlKey || e.metaKey || e.altKey,
    composing: e.isComposing || e.key === "Process" || e.keyCode === 229, onControl });
}

export interface ReviewKeyState { value: RdiValue; highlight: number; selected: number | null }
/** Effetto di un'azione da tastiera sullo stato del passo; `run` = conferma o salto da eseguire,
 *  `focus` = portare il fuoco sull'opzione evidenziata (evidenziazione e fuoco coincidono). */
export function reduceKey(a: KeyAction, s: ReviewKeyState,
  ctx: { task: RdiTask; options: RdiOption[]; cases: RdiCase[]; filter: Filter }): ReviewKeyState & { run?: "confirm" | "skip"; focus?: true } {
  switch (a.type) {
    case "set": return { ...s, value: a.value };
    case "toggle": {
      const o = ctx.options[s.highlight];
      if (!o) return s;
      return { ...s, value: ctx.task === "topic" ? toggleClosed(ctx.options, Array.isArray(s.value) ? s.value : [], String(o.value)) : o.value };
    }
    case "move": return { ...s, highlight: Math.min(Math.max(0, ctx.options.length - 1), Math.max(0, s.highlight + a.delta)), focus: true };
    case "case": return { ...s, selected: nextCase(filterCases(ctx.cases, ctx.filter), s.selected, a.delta) };
    case "confirm": return { ...s, run: "confirm" };
    case "skip": return { ...s, run: "skip" };
  }
}

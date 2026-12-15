import type { RdiCase, RdiOption, RdiSentimentEvidence, RdiTask } from "@/api";
import { pct } from "./format";

export const MAX_TOPICS = 5;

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

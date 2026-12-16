import type { RdiCase, RdiOption, RdiSentimentEvidence, RdiTask, RdiTopicEvidence, RdiValue } from "@/api";
import { MAX_TOPICS, closeTopics, requiredAncestors } from "./reviewKeys";

/** Filtri della tabella: stato del caso, motivo della segnalazione, testo o id. */
export type RowFilter = "todo" | "reviewed" | "all";
export const ROW_FILTER_LABEL: Record<RowFilter, string> = { todo: "Da rivedere", reviewed: "Rivisti", all: "Tutti" };
export type RowStatus = "todo" | "confirmed" | "corrected";
export const STATUS_TEXT: Record<RowStatus, string> = { todo: "da rivedere", confirmed: "confermato", corrected: "corretto" };

export const sameValue = (a: RdiValue, b: RdiValue) =>
  Array.isArray(a) && Array.isArray(b) ? a.length === b.length && a.every((x) => b.includes(x)) : a === b;

/** Valore in vigore: la decisione salvata, altrimenti quello del modello. */
export const currentValue = (c: RdiCase): RdiValue => c.decision?.value ?? c.model;
export function rowStatus(c: RdiCase): RowStatus {
  if (!c.decision) return "todo";
  return c.decision.confirmed_model || sameValue(c.decision.value, c.model) ? "confirmed" : "corrected";
}
/** Risposta dell'LLM sul caso (null se assente o nel topic modeling); i topic sono chiusi sui genitori obbligatori. */
export function llmValue(task: RdiTask, c: RdiCase, options: RdiOption[]): RdiValue | null {
  if (task === "sentiment") return (c.evidence as RdiSentimentEvidence).llm?.label ?? null;
  if (task === "topic") {
    const t = (c.evidence as RdiTopicEvidence).llm_topics;
    return t ? closeTopics(options, t) : null;
  }
  return null;
}
/** Coda dei casi: prima quelli dove serve una persona, a parte quelli in cui i due motori concordano. */
export type Queue = "priority" | "rest" | "all";
export const inQueue = (c: RdiCase, queue: Queue) => queue === "all" || (queue === "priority") === (c.priority !== false);
/** Un caso, un solo revisore: assegnato a un'altra persona = sola lettura. */
export const isLocked = (c: RdiCase, me?: string | null) => !!c.assignee && c.assignee !== me;
export function filterRows(cases: RdiCase[], f: { status: RowFilter; reason: string; q: string; queue?: Queue; who?: string;
  /** Righe appena decise: restano in «Da rivedere» finché non si cambia vista, per poter finire o correggere la scelta. */
  keep?: Set<number> }): RdiCase[] {
  const q = f.q.trim().toLowerCase();
  return cases.filter((c) => (f.status === "all" || (f.status === "todo") === !c.decision || (f.status === "todo" && !!f.keep?.has(c.index)))
    && inQueue(c, f.queue ?? "all") && (!f.who || c.assignee === f.who)
    && (!f.reason || c.reasons.includes(f.reason))
    && (!q || c.text.toLowerCase().includes(q) || c.post_id.toLowerCase().includes(q)));
}
/** Topic scelti dal motore locale, ricostruiti dalle prove: quelli sopra la propria soglia più il più debole fra gli
 *  scelti (se nessuno supera la soglia il motore tiene comunque il più vicino), senza il più forte fra gli esclusi.
 *  null = probabilità non disponibili. */
export function localTopics(c: RdiCase, options: RdiOption[]): string[] | null {
  const e = c.evidence as RdiTopicEvidence;
  const rows = e.candidates.filter((x) => x.probability !== null && x.threshold !== null);
  if (!rows.length) return null;
  const on = new Set(rows.filter((x) => x.probability! >= x.threshold!).map((x) => x.topic));
  if (e.decisions?.selected) on.add(e.decisions.selected.topic);
  if (e.decisions?.excluded) on.delete(e.decisions.excluded.topic);
  return closeTopics(options, [...on]);
}
export const reasonsOf = (cases: RdiCase[]) => [...new Set(cases.flatMap((c) => c.reasons))];

/** Topic proposti sulla riga: quelli in vigore, del modello, dell'LLM e i candidati del modello locale. */
export function topicChoices(c: RdiCase): string[] {
  const e = c.evidence as RdiTopicEvidence;
  const cur = currentValue(c) as string[];
  return [...new Set([...cur, ...(c.model as string[]), ...(e.llm_topics ?? []), ...e.candidates.map((x) => x.topic)])];
}
/** Toglie un topic e quelli che lo richiedono come genitore (altrimenti la chiusura lo rimetterebbe). */
export function removeTopic(options: RdiOption[], value: string[], topic: string): string[] {
  return value.filter((v) => v !== topic && !requiredAncestors(options, v).includes(topic));
}

export type BulkKind = "model" | "llm" | "set" | "remove";
/** Valori di un'azione massiva per i casi scelti. Un post compare una volta sola (gli id possono ripetersi nel test);
 *  i casi in cui l'azione non si può applicare (nessuna risposta dell'LLM, troppi topic) restano fuori e si contano. */
export function bulkItems(task: RdiTask, kind: BulkKind, cases: RdiCase[], options: RdiOption[], value?: RdiValue):
  { items: { post_id: string; value: RdiValue }[]; skipped: number } {
  const items: { post_id: string; value: RdiValue }[] = [];
  const seen = new Set<string>();
  let skipped = 0;
  for (const c of cases) {
    if (seen.has(c.post_id)) continue;
    seen.add(c.post_id);
    let v: RdiValue | null = null;
    if (kind === "model") v = c.model;
    else if (kind === "llm") v = llmValue(task, c, options);
    else if (task === "topic") {
      const cur = currentValue(c) as string[];
      v = kind === "set" ? closeTopics(options, [...cur, String(value)]) : removeTopic(options, cur, String(value));
      if ((v as string[]).length > MAX_TOPICS) v = null;
    } else v = value ?? null;
    if (v === null) skipped += 1;
    else items.push({ post_id: c.post_id, value: v });
  }
  return { items, skipped };
}

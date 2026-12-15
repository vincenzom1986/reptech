import type { RdiRun, RdiRunStatus, RdiTask, RdiValue } from "@/api";
import type { StatusVariant } from "@/design-system";

export const STATUS_LABEL: Record<RdiRunStatus, string> = {
  queued: "In coda", running: "In esecuzione", cancel_requested: "Interruzione…", done: "Completato",
  failed: "Fallito", cancelled: "Interrotto",
};
export const STATUS_VARIANT: Record<RdiRunStatus, StatusVariant> = {
  queued: "neutral", running: "info", cancel_requested: "warning", done: "success", failed: "danger", cancelled: "neutral",
};
export const ACTIVE: RdiRunStatus[] = ["queued", "running", "cancel_requested"];
export const DELIVERABLES = ["predizioni_classificazione.csv", "assegnazioni_topic_modeling.csv", "descrizione_topic_modeling.csv"];
export const METHOD_PDF = "metodologia.pdf";
export const TASKS: RdiTask[] = ["sentiment", "topic", "topic_modeling"];
export const TASK_LABEL: Record<RdiTask, string> = { sentiment: "Sentiment", topic: "Topic", topic_modeling: "Topic modeling" };

export function fmtTime(s: string | null | undefined): string {
  return s ? new Date(s).toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" }) : "—";
}
export function elapsedSeconds(r: Pick<RdiRun, "started_at" | "finished_at">, now = Date.now()): number | null {
  if (!r.started_at) return null;
  const end = r.finished_at ? new Date(r.finished_at).getTime() : now;
  return Math.max(0, Math.round((end - new Date(r.started_at).getTime()) / 1000));
}
export function mmss(s: number): string {
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  const ss = String(sec).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}
export function elapsed(r: Pick<RdiRun, "started_at" | "finished_at">, now = Date.now()): string {
  const s = elapsedSeconds(r, now);
  return s === null ? "" : mmss(s);
}
export const num = (v?: number | null) => (v === undefined || v === null ? "—" : v.toLocaleString("it-IT", { maximumFractionDigits: 2 }));
export const pct = (v?: number | null) => (v === undefined || v === null ? "—" : `${Math.round(v * 100)}%`);

/** Valore leggibile di una decisione o di un output (stesse regole del backend). */
export function fmtValue(task: RdiTask, v: RdiValue, names: Record<string, string>): string {
  if (task === "topic") return Array.isArray(v) && v.length ? v.join(" | ") : "nessun topic";
  if (task === "topic_modeling") {
    const id = Number(v);
    return id === -1 ? "-1 · outlier" : `${id}${names[String(id)] ? ` · ${names[String(id)]}` : ""}`;
  }
  return String(v);
}

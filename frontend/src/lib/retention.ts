/** Conservazione dei dati (RNF-PRIV-OBB-004): controlli e testi della scheda di Configurazione.
 *  Stessa regola di `backend/app/reptech/retention.py:validate_months` (il server ricontrolla). */

export const MIN_MONTHS = 1;
export const MAX_MONTHS = 120;
export const RETENTION_LABEL = {
  social_months: "Contenuti social e interazioni digitali – mesi",
  news_months: "Articoli di stampa – mesi",
} as const;
export type RetentionField = keyof typeof RETENTION_LABEL;
export const WHOLE_CONTRACT = "per tutta la durata del contratto";

/** Campo vuoto = null (per tutta la durata del contratto); altrimenti intero 1–120. */
export function parseMonths(field: RetentionField, raw: string): { value: number | null; error: string | null } {
  const t = raw.trim();
  if (t === "") return { value: null, error: null };
  const ok = /^\d+$/.test(t) && Number(t) >= MIN_MONTHS && Number(t) <= MAX_MONTHS;
  return ok ? { value: Number(t), error: null } : {
    value: null,
    error: `«${RETENTION_LABEL[field]}»: inserire un numero intero tra ${MIN_MONTHS} e ${MAX_MONTHS}, oppure lasciare vuoto (conservazione ${WHOLE_CONTRACT}).`,
  };
}

export function monthsText(m: number | null): string {
  if (m === null) return WHOLE_CONTRACT;
  return m === 1 ? "1 mese" : `${m} mesi`;
}

const n = (x: number) => x.toLocaleString("it-IT");

export function contentsText(social: number, news: number): string {
  const total = social + news;
  const parts = [`${n(social)} social`, `${n(news)} ${news === 1 ? "articolo" : "articoli"}`];
  return `${n(total)} ${total === 1 ? "contenuto" : "contenuti"} (${parts.join(", ")})`;
}

// --- estrazione e cancellazione su richiesta ------------------------------------------------------

export type ContentKind = "all" | "social" | "news";
export interface ContentFilters { kind: ContentKind; date_from: string; date_to: string; entity: string }
export const EMPTY_FILTERS: ContentFilters = { kind: "all", date_from: "", date_to: "", entity: "" };
export const KIND_LABEL: Record<ContentKind, string> = {
  all: "Tutti i contenuti", social: "Contenuti social e interazioni digitali", news: "Articoli di stampa",
};

/** Messaggio se i filtri non sono coerenti, altrimenti null. */
export function filtersError(f: ContentFilters): string | null {
  if (f.date_from && f.date_to && f.date_from > f.date_to) return "La data iniziale non può essere successiva alla data finale.";
  return null;
}

export function filtersQuery(f: ContentFilters): string {
  const q = new URLSearchParams();
  if (f.kind !== "all") q.set("kind", f.kind);
  if (f.date_from) q.set("date_from", f.date_from);
  if (f.date_to) q.set("date_to", f.date_to);
  if (f.entity) q.set("entity", f.entity);
  return q.toString();
}

const itDate = (iso: string) => iso.split("-").reverse().join("/");

/** Descrizione dei filtri per la finestra di conferma. */
export function filtersText(f: ContentFilters, entityName?: string): string {
  const bits = [KIND_LABEL[f.kind].toLowerCase()];
  if (f.date_from && f.date_to) bits.push(`dal ${itDate(f.date_from)} al ${itDate(f.date_to)}`);
  else if (f.date_from) bits.push(`dal ${itDate(f.date_from)}`);
  else if (f.date_to) bits.push(`fino al ${itDate(f.date_to)}`);
  else bits.push("di qualsiasi data");
  if (f.entity) bits.push(`relativi all'ente ${entityName || f.entity}`);
  return bits.join(", ");
}

export interface Counts { social: number; news: number; total: number }

/** Flusso della cancellazione su richiesta: conteggio → conferma esplicita → cancellazione → esito. */
export type DeleteFlow =
  | { step: "idle" }
  | { step: "counting" }
  | { step: "confirm"; counts: Counts }
  | { step: "deleting"; counts: Counts }
  | { step: "done"; deleted: Counts }
  | { step: "error"; message: string };
export type DeleteAction =
  | { type: "count" } | { type: "counted"; counts: Counts } | { type: "confirm" } | { type: "cancel" }
  | { type: "deleted"; deleted: Counts } | { type: "fail"; message: string };

export function deleteFlow(s: DeleteFlow, a: DeleteAction): DeleteFlow {
  switch (a.type) {
    case "count": return s.step === "deleting" ? s : { step: "counting" };
    case "counted":
      if (s.step !== "counting") return s;
      return a.counts.total > 0 ? { step: "confirm", counts: a.counts }
        : { step: "error", message: "Nessun contenuto corrisponde ai filtri: non c'è nulla da cancellare." };
    case "confirm": return s.step === "confirm" ? { step: "deleting", counts: s.counts } : s;
    case "cancel": return s.step === "confirm" ? { step: "idle" } : s;
    case "deleted": return s.step === "deleting" ? { step: "done", deleted: a.deleted } : s;
    case "fail": return { step: "error", message: a.message };
  }
}

export function confirmText(c: Counts, filtersDesc: string): string {
  return `Stai per cancellare definitivamente ${contentsText(c.social, c.news)}: ${filtersDesc}. ` +
    "Saranno cancellate anche le analisi collegate (sentiment, enti, topic, interlocuzioni). " +
    "L'operazione è irreversibile e resterà traccia nel registro di sicurezza.";
}

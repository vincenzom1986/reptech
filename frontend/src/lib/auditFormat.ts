/** Dettaglio di un evento del registro di sicurezza in italiano (le chiavi arrivano dal server). */
const KEY_LABEL: Record<string, string> = {
  project_id: "progetto", kind: "tipo", upload_id: "caricamento", status: "stato", file: "file", apply_now: "applica subito",
  notice_version: "condizioni accettate (versione)", reason: "motivo", path: "percorso", method: "metodo", role: "ruolo",
  member: "utente", from: "da", to: "a", provider: "fornitore", action: "azione", name: "nome", rows: "righe",
  model_id: "modello", source_id: "fonte", field: "campo", rule: "regola", section: "sezione", audience: "pubblico",
  minutes: "minuti", attempts: "tentativi", email: "e-mail",
  social_months: "social (mesi)", news_months: "articoli (mesi)", before: "prima", trigger: "origine", social: "social",
  news: "articoli", date_from: "dal", date_to: "al", entity: "ente", cutoff_social: "termine social",
  cutoff_news: "termine articoli", error: "errore",
};
const VALUE_LABEL: Record<string, string> = {
  set: "impostato", reset: "ripristinato", delete: "eliminato", create: "creato", update: "modificato",
  valid: "valido", invalid: "non valido", scadenza: "scadenza dei termini", richiesta: "richiesta del Supervisor",
  all: "tutti", owner: "titolare", admin: "amministratore", member: "membro",
};

function value(v: unknown): string {
  if (v === true) return "sì";
  if (v === false) return "no";
  if (v === null || v === undefined) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return VALUE_LABEL[String(v)] ?? String(v);
}

export function auditDetailText(d: Record<string, unknown> | null | undefined): string {
  if (!d) return "";
  return Object.entries(d).map(([k, v]) => `${KEY_LABEL[k] ?? k}: ${value(v)}`).join(" · ");
}

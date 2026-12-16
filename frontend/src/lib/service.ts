/** Requisiti di servizio: testi e conti per avvisi di manutenzione, Help Desk, flussi anagrafica/ruoli,
 *  password e accesso federato (funzioni pure). */

export interface Notice {
  id: number; starts_at: string; ends_at: string; message: string;
  state: "programmato" | "in corso" | "concluso" | "annullato";
  created_by: string | null; created_at: string | null; emailed_at: string | null; emailed_to: number; advance_hours: number;
}
export interface NoticeCreated extends Notice { late: boolean; email_failed: string[]; no_contacts: boolean; no_mail: boolean }

const ROME: Intl.DateTimeFormatOptions = { timeZone: "Europe/Rome", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" };

/** «17/12/2026 alle 22:00», in ora italiana qualunque sia il fuso del browser. */
export function dateTimeIt(iso: string): string {
  const p = Object.fromEntries(new Intl.DateTimeFormat("it-IT", ROME).formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month}/${p.year} alle ${p.hour}:${p.minute}`;
}

export function noticeText(n: Pick<Notice, "starts_at" | "ends_at" | "state">): string {
  const when = `dal ${dateTimeIt(n.starts_at)} al ${dateTimeIt(n.ends_at)} (ora italiana)`;
  return n.state === "in corso"
    ? `Manutenzione in corso: il servizio può non essere disponibile ${when}.`
    : `Manutenzione programmata: il servizio non sarà disponibile ${when}.`;
}

/** Esito dell'invio dell'e-mail ai referenti dopo la pubblicazione: testo e se va segnalato come problema. */
export function noticeMailOutcome(n: Pick<NoticeCreated, "no_contacts" | "no_mail" | "emailed_to" | "email_failed">): { ok: boolean; text: string } {
  if (n.no_contacts) return { ok: false, text: "Nessun referente configurato: l'e-mail non è partita." };
  if (n.no_mail) return { ok: false, text: "La posta in uscita non è configurata: l'e-mail ai referenti non è partita." };
  const sent = `E-mail inviata a ${n.emailed_to} ${n.emailed_to === 1 ? "referente" : "referenti"}`;
  return n.email_failed.length ? { ok: false, text: `${sent}; non recapitata a: ${n.email_failed.join(", ")}.` } : { ok: true, text: `${sent}.` };
}

/** Valore di un `<input type="datetime-local">` (ora del browser) → ISO UTC; stringa vuota o non valida → null. */
export function localToIso(value: string): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

/** Controllo del modulo dell'avviso prima dell'invio: messaggio d'errore oppure null. */
export function noticeFormError(start: string, end: string, now: Date = new Date()): string | null {
  const s = localToIso(start), e = localToIso(end);
  if (!s || !e) return "Indica data e ora di inizio e di fine.";
  if (new Date(e) <= new Date(s)) return "La fine deve essere successiva all'inizio.";
  if (new Date(e) <= now) return "La manutenzione indicata è già conclusa.";
  return null;
}

/** Preavviso inferiore alle 24 ore richieste dal capitolato (RNF-LIV-OBB-002). */
export function underNotice(start: string, now: Date = new Date()): boolean {
  const s = localToIso(start);
  return !!s && new Date(s).getTime() - now.getTime() < 24 * 3600 * 1000;
}

export type ImportKind = "users" | "roles";
export type ImportOutcome = "ok" | "partial" | "rejected";
export interface ImportResult {
  id?: number; kind: ImportKind; filename: string | null; outcome: ImportOutcome; dry_run?: boolean;
  counts: Record<string, number>; errors: Array<{ row: number | null; error: string }>;
  origin?: string; run_by?: string | null; created_at?: string | null;
}

export const KIND_LABEL: Record<ImportKind, string> = { users: "Anagrafica utenti", roles: "Ruoli" };
export const OUTCOME_LABEL: Record<ImportOutcome, string> = { ok: "Riuscito", partial: "Parziale", rejected: "Respinto" };
export const OUTCOME_VARIANT: Record<ImportOutcome, "success" | "warning" | "danger"> = { ok: "success", partial: "warning", rejected: "danger" };

const COUNT_LABELS: Record<ImportKind, Array<[string, string, string]>> = {
  users: [["created", "nuovo", "nuovi"], ["updated", "variato", "variati"], ["reactivated", "riattivato", "riattivati"],
    ["deactivated", "disattivato", "disattivati"], ["unchanged", "invariato", "invariati"]],
  roles: [["assigned", "ruolo assegnato", "ruoli assegnati"], ["changed", "ruolo cambiato", "ruoli cambiati"],
    ["removed", "ruolo tolto", "ruoli tolti"], ["unchanged", "invariato", "invariati"]],
};

/** «3 nuovi, 1 variato, 2 righe scartate» — solo le voci diverse da zero. */
export function importSummary(r: Pick<ImportResult, "kind" | "counts" | "outcome">): string {
  if (r.outcome === "rejected") return "File respinto: nessuna modifica applicata";
  const parts = COUNT_LABELS[r.kind].filter(([k]) => (r.counts[k] ?? 0) > 0)
    .map(([k, one, many]) => `${r.counts[k]} ${r.counts[k] === 1 ? one : many}`);
  const err = r.counts.errors ?? 0;
  if (err > 0) parts.push(`${err} ${err === 1 ? "riga scartata" : "righe scartate"}`);
  return parts.length ? parts.join(", ") : "Nessuna variazione";
}

export interface PasswordRules { strict: boolean; min_length: number; history: number; max_age_days: number }
export interface PasswordStatus { must_change: boolean; expires_at: string | null; days_left: number | null; warn: boolean; rules?: PasswordRules }

/** Regole non rispettate dalla nuova password (lo stesso controllo lo rifà il server). */
export function passwordProblems(pw: string, rules: Pick<PasswordRules, "strict" | "min_length"> | undefined): string[] {
  if (!rules?.strict) return [];
  const out: string[] = [];
  if (pw.length < rules.min_length) out.push(`almeno ${rules.min_length} caratteri`);
  if (!/\p{Ll}/u.test(pw)) out.push("una lettera minuscola");
  if (!/\p{Lu}/u.test(pw)) out.push("una lettera maiuscola");
  if (!/\d/.test(pw)) out.push("una cifra");
  if (!/[^\p{L}\p{N}\s]/u.test(pw)) out.push("un carattere speciale");
  return out;
}

export function expiryText(st: Pick<PasswordStatus, "days_left">): string {
  const d = st.days_left ?? 0;
  return d <= 0 ? "La password scade oggi." : d === 1 ? "La password scade domani." : `La password scade tra ${d} giorni.`;
}

const SAML_ERRORS: Record<string, string> = {
  unknown: "L'utenza non è presente nell'anagrafica trasmessa dalla Banca.",
  norole: "All'utenza non è assegnato un ruolo RepTech.",
  inactive: "L'utenza non è più attiva.",
  notice: "Per accedere occorre accettare le condizioni d'uso.",
  expired: "La richiesta di accesso è scaduta: riprova.",
  unsolicited: "La richiesta di accesso non è più valida: riprova.",
  denied: "L'autenticazione presso la Banca non è riuscita.",
};
/** Messaggio per `?saml_error=<codice>`; i dettagli tecnici restano nel registro di sicurezza. */
export function samlErrorMessage(code: string | null): string | null {
  if (!code) return null;
  return SAML_ERRORS[code] ?? "Accesso con l'account della Banca non riuscito. Se il problema si ripete, contatta l'Help Desk.";
}

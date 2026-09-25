/** Controlli sui campi (RNF-ACC-OBB-005): stessa logica di `backend/app/reptech/field_rules.py`,
 *  eseguita nel browser prima dell'invio (il server ricontrolla comunque). */
export interface FieldRule { required?: boolean; min?: number; max?: number; pattern?: string; allowed?: string[]; message?: string }
export interface FieldRuleRow {
  field: string; label: string; kind: "text" | "int" | "number"; rule: FieldRule; default: FieldRule;
  customized: boolean; updated_by: string | null;
}

const fmt = (x: number) => (Number.isInteger(x) ? String(x) : String(x).replace(".", ","));

/** null se il valore rispetta la regola, altrimenti il messaggio per l'utente. */
export function checkField(row: Pick<FieldRuleRow, "label" | "kind" | "rule">, value: unknown): string | null {
  const { label, kind, rule } = row;
  const msg = rule.message;
  const empty = value === null || value === undefined || (typeof value === "string" && value.trim() === "");
  if (empty) return rule.required ? (msg ?? `«${label}» è obbligatorio.`) : null;
  let text: string;
  if (kind === "int" || kind === "number") {
    const num = typeof value === "number" ? value : Number(String(value).replace(",", "."));
    if (!Number.isFinite(num)) return msg ?? `«${label}» deve essere un numero.`;
    if (kind === "int" && !Number.isInteger(num)) return msg ?? `«${label}» deve essere un numero intero.`;
    if (rule.min !== undefined && num < rule.min) return msg ?? `«${label}» deve essere almeno ${fmt(rule.min)}.`;
    if (rule.max !== undefined && num > rule.max) return msg ?? `«${label}» deve essere al massimo ${fmt(rule.max)}.`;
    text = fmt(num);
  } else {
    text = String(value).trim();
    if (rule.min !== undefined && text.length < rule.min) return msg ?? `«${label}» deve contenere almeno ${fmt(rule.min)} caratteri.`;
    if (rule.max !== undefined && text.length > rule.max) return msg ?? `«${label}» può contenere al massimo ${fmt(rule.max)} caratteri.`;
  }
  if (rule.pattern) {
    let ok = true;
    try { ok = new RegExp(`^(?:${rule.pattern})$`).test(text); } catch { ok = true; }   // regola non valida nel browser: decide il server
    if (!ok) return msg ?? `«${label}» non ha il formato richiesto.`;
  }
  if (rule.allowed?.length && !rule.allowed.includes(text)) return msg ?? `«${label}» deve essere uno di: ${rule.allowed.join(", ")}.`;
  return null;
}

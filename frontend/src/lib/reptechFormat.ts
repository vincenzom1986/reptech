import type { SentimentClass } from "@/api";

/** Durata in minuti → "45 min" | "2 h 5 min" | "1 g 3 h". */
export function formatMinutes(min: number | null | undefined): string {
  if (min === null || min === undefined || Number.isNaN(min)) return "—";
  const m = Math.round(min);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${d} g ${h % 24} h` : `${d} g`;
}

/** Lingua del contenuto (RF-SOCIAL-OBB-011): «und» è la lingua non determinata (testo insufficiente). */
export function languageLabel(code: string): string {
  return code === "und" ? "non determinata" : code;
}

/** Dicitura della lingua nel lettore: se dedotta dal testo (fonte senza lingua) lo dichiara. */
export function languageText(code: string | null | undefined, origin: string | null | undefined): string | null {
  if (!code) return null;
  return `lingua: ${languageLabel(code)}${origin === "dedotta" && code !== "und" ? " (dedotta dal testo)" : ""}`;
}

/** Categorie degli account non privati (come in `backend/app/reptech/non_private.py`). */
export const NON_PRIVATE_CATEGORY_LABEL: Record<string, string> = {
  testata: "Testata o giornalista", azienda: "Azienda", istituzione: "Istituzione", associazione: "Associazione", altro: "Altro",
};

/** Dicitura dell'autore di un post degli utenti nel lettore: «utente privato», oppure perché non lo è
 *  (è nell'elenco degli account non privati, o la fonte lo dichiara). Enti e articoli: nulla. */
export function authorStatusText(m: { is_private_user?: boolean | null; non_private_reason?: string | null }): string | null {
  if (m.is_private_user == null) return null;
  if (m.is_private_user) return "utente privato";
  const reason = m.non_private_reason ?? "";
  const cut = reason.indexOf(":");
  const kind = cut < 0 ? "" : reason.slice(0, cut);
  const value = cut < 0 ? "" : reason.slice(cut + 1);
  if (kind === "elenco") return `account non privato: ${(NON_PRIVATE_CATEGORY_LABEL[value] ?? value).toLowerCase()}`;
  if (kind === "fonte") return `account non privato (dichiarato dalla fonte: ${value})`;
  return "account non privato";
}

/** Tempi presenti su un'interlocuzione oltre alla prima risposta (RF-SOCIAL-OBB-005), dall'interlocuzione:
 *  intervento dell'ente, risoluzione dichiarata dall'ente, conferma dell'utente. Solo quelli valorizzati. */
export function interlocutionTimes(i: {
  intervention_minutes?: number | null; entity_resolution_minutes?: number | null; user_confirmation_minutes?: number | null;
}): string[] {
  const out: string[] = [];
  if (i.intervention_minutes != null) out.push(`intervento dopo ${formatMinutes(i.intervention_minutes)}`);
  if (i.entity_resolution_minutes != null) out.push(`risoluzione dichiarata dall'ente dopo ${formatMinutes(i.entity_resolution_minutes)}`);
  if (i.user_confirmation_minutes != null) out.push(`conferma dell'utente dopo ${formatMinutes(i.user_confirmation_minutes)}`);
  return out;
}

export function formatPct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${v.toLocaleString("it-IT", { maximumFractionDigits: 1 })}%`;
}

export function formatScore(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : v.toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

/** Dicitura breve del metodo con cui è stato ottenuto lo score di sentiment (accanto allo score). */
export const SCORE_METHOD_TEXT: Record<string, string> = {
  modello: "dal modello", valore_atteso: "valore atteso sulle probabilità", classe: "valore della classe",
};
export const SCORE_METHOD_HINT: Record<string, string> = {
  modello: "Score proposto dal modello linguistico insieme alla classe, riportato nell'intervallo della classe",
  valore_atteso: "Score ricavato come valore atteso sulle probabilità delle cinque classi, riportato nell'intervallo della classe",
  classe: "Score pari al valore fisso della classe: il contenuto è stato classificato prima dello score continuo, oppure il modello non ha proposto uno score valido",
};
export function scoreMethodText(method: string | null | undefined): string | null {
  return method ? SCORE_METHOD_TEXT[method] ?? null : null;
}

/** Colori delle 5 classi (token --neg/--neu/--pos, intensità per le classi "fortemente"). */
/** Colore del testo leggibile (contrasto ≥ 4,5:1, WCAG 1.4.3) sopra un'etichetta colorata:
 *  scuro sui colori chiari/medi, bianco sui colori scuri. */
const DARK = "hsl(var(--foreground))";
const LIGHT = "#ffffff";
export function chipStyle(background: string | undefined, text: string = DARK): { background: string; color: string } {
  return { background: background ?? "hsl(var(--neu))", color: text };
}

export const SENTIMENT_COLORS: Record<SentimentClass, string> = {
  "fortemente negativo": "hsl(var(--neg))",
  negativo: "hsl(var(--neg) / 0.55)",
  neutro: "hsl(var(--neu))",
  positivo: "hsl(var(--pos) / 0.55)",
  "fortemente positivo": "hsl(var(--pos))",
};

export const SENTIMENT_SHORT: Record<SentimentClass, string> = {
  "fortemente negativo": "Molto neg.", negativo: "Negativo", neutro: "Neutro", positivo: "Positivo",
  "fortemente positivo": "Molto pos.",
};

// Nomi dei topic dal Dizionario Tematico (impostati dalla barra filtri al caricamento dei meta)
let TOPIC_NAMES: Record<string, string> = {};
export function setTopicNames(names: Record<string, string> | undefined): void {
  TOPIC_NAMES = names ?? {};
}

export function topicLabel(t: string | null | undefined): string {
  if (!t || t === "__none__") return "Nessun topic";
  return TOPIC_NAMES[t] ?? t.replace(/_/g, " ");
}

export const MATCH_METHOD_LABEL: Record<string, string> = {
  metadata: "dai metadati del thread", heuristic: "stimata (risposta entro 7 gg che cita l'utente)", none: "nessuna risposta",
};

/** Esito delle interlocuzioni con risposta (RF-WEB-DASH-SOC-OBB-009). */
export const OUTCOME_ORDER = ["positivo", "negativo", "in_privato", "non_determinato"] as const;
export const OUTCOME_LABEL: Record<string, string> = {
  positivo: "Esito positivo", negativo: "Esito negativo", in_privato: "In privato, senza seguito", non_determinato: "Non determinato",
};
export const OUTCOME_TEXT: Record<string, string> = { positivo: DARK, negativo: DARK, in_privato: LIGHT, non_determinato: DARK };
export const OUTCOME_COLOR: Record<string, string> = {
  positivo: "hsl(var(--pos))", negativo: "hsl(var(--neg))", in_privato: "hsl(var(--primary))", non_determinato: "hsl(var(--neu))",
};

/** "2026-05" → "mag 2026"; "2026" resta "2026". */
export function periodLabel(p: string): string {
  if (p.length === 4) return p;
  const [y, m] = p.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("it-IT", { month: "short", year: "numeric" });
}

/** Serie del grafico mensile per ambito: oltre ai topic, "altri ambiti" e "nessun ambito". */
export function topicSeriesLabel(t: string): string {
  if (t === "__other__") return "Altri ambiti";
  if (t === "__none__") return "Nessun ambito";
  return topicLabel(t);
}

/** Motivi di esclusione dal dataset di interesse (RF-SOCIAL-OBB-002, RF-NEWS-OBB-002). */
export const EXCLUSION_LABEL: Record<string, string> = {
  sponsor: "post sponsorizzati",
  empty_body: "articoli senza corpo",
  no_title: "articoli senza titolo",
  short_title: "titoli troppo corti",
  title_only: "articoli con il solo titolo",
  roundup: "rubriche, rassegne e quotazioni",
  multi_entity: "articoli che citano troppi enti",
  duplicate: "articoli duplicati",
};

export function exclusionSummary(ex: Record<string, number> | null | undefined): string {
  const parts = Object.entries(ex ?? {}).filter(([, v]) => v > 0)
    .map(([k, v]) => `${v.toLocaleString("it-IT")} ${EXCLUSION_LABEL[k] ?? k}`);
  return parts.length ? `Esclusi: ${parts.join(", ")}` : "";
}

/** Frase leggibile di un'anomalia sugli articoli (RF-NEWS-QUAN-002). */
export function anomalyText(a: { kind: "volume" | "sentiment"; name: string; month: string; value: number; baseline: number }): string {
  const when = periodLabel(a.month);
  if (a.kind === "volume") {
    return `${a.name}: ${a.value.toLocaleString("it-IT")} articoli su tematiche di tutela a ${when}, contro una media di ${a.baseline.toLocaleString("it-IT")} al mese`;
  }
  return `${a.name}: score medio degli articoli sceso a ${formatScore(a.value)} a ${when} (prima ${formatScore(a.baseline)})`;
}

/** Toni (RF-SOCIAL-QUAL-001): etichette e colori (caldi = carica negativa crescente). */
export const TONE_LABEL: Record<string, string> = {
  minaccia: "Minaccia di azione", rabbia: "Rabbia / indignazione", sarcasmo: "Sarcasmo / ironia",
  frustrazione: "Frustrazione / esasperazione", preoccupazione: "Preoccupazione / ansia",
  richiesta: "Richiesta di aiuto", apprezzamento: "Apprezzamento", neutro: "Neutro / informativo",
};
export const TONE_COLOR: Record<string, string> = {
  minaccia: "hsl(345 80% 38%)", rabbia: "hsl(var(--neg))", sarcasmo: "hsl(280 55% 42%)",
  frustrazione: "hsl(25 90% 55%)", preoccupazione: "hsl(45 90% 50%)", richiesta: "hsl(var(--primary))",
  apprezzamento: "hsl(var(--pos))", neutro: "hsl(var(--neu))",
};

/** Testo delle etichette dei toni: bianco sui toni scuri (minaccia, sarcasmo, richiesta), scuro sugli altri. */
export const TONE_TEXT: Record<string, string> = {
  minaccia: LIGHT, sarcasmo: LIGHT, richiesta: LIGHT, rabbia: DARK, frustrazione: DARK, preoccupazione: DARK,
  apprezzamento: DARK, neutro: DARK,
};

/** "0,82" → "alta (0,82)": fasce di confidenza del tono. */
export function confidenceText(c: number | null | undefined): string {
  if (c === null || c === undefined) return "—";
  const band = c >= 0.85 ? "alta" : c >= 0.7 ? "buona" : c >= 0.5 ? "media" : "bassa";
  return `${band} (${c.toLocaleString("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 })})`;
}

const SOCIAL_ANOMALY_UNIT: Record<string, string> = { interlocutions: "interlocuzioni", reposts: "repost", likes: "like" };

/** Frase leggibile di un'anomalia sui social (RF-SOCIAL-QUAN-002). */
export function socialAnomalyText(a: { kind: string; name: string; month: string; value: number; baseline: number }): string {
  const unit = SOCIAL_ANOMALY_UNIT[a.kind] ?? a.kind;
  return `${a.name}: ${a.value.toLocaleString("it-IT")} ${unit} a ${periodLabel(a.month)}, contro una media di ${a.baseline.toLocaleString("it-IT")} al mese`;
}

export const RUN_STATUS_LABEL: Record<string, string> = {
  queued: "in coda per il worker ML", running: "in elaborazione", done: "completato", failed: "non riuscito",
};

/** Salva un file ricevuto dal server (Blob o base64) con il nome indicato. */
export function base64ToBlob(b64: string, type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"): Blob {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type });
}

export function saveBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const BACKEND_LABEL: Record<string, string> = {
  llm: "LLM", lexicon: "Lessicale (ripiego)", trained: "Addestrato", fake: "Test", other: "Storico",
};

/** Importi (finanziamenti, raccolta): "31 mld €", "450 mln €". */
export function formatAmount(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  if (Math.abs(v) >= 1e9) return `${(v / 1e9).toLocaleString("it-IT", { maximumFractionDigits: 1 })} mld €`;
  if (Math.abs(v) >= 1e6) return `${(v / 1e6).toLocaleString("it-IT", { maximumFractionDigits: 1 })} mln €`;
  return `${v.toLocaleString("it-IT", { maximumFractionDigits: 0 })} €`;
}

/** Valori per 100.000 rapporti: due decimali sotto 10, uno sotto 100, interi oltre. */
export function formatRate(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  const d = Math.abs(v) < 10 ? 2 : Math.abs(v) < 100 ? 1 : 0;
  return v.toLocaleString("it-IT", { maximumFractionDigits: d, minimumFractionDigits: 0 });
}

/** Correlazione di rango → lettura in parole. */
export function correlationLabel(rho: number | null | undefined): string {
  if (rho === null || rho === undefined) return "non calcolabile (servono almeno 3 enti con dati)";
  const a = Math.abs(rho);
  const force = a >= 0.7 ? "forte" : a >= 0.4 ? "moderata" : a >= 0.2 ? "debole" : "assente";
  return force === "assente" ? `nessuna correlazione (ρ ${rho.toLocaleString("it-IT")})`
    : `correlazione ${force} ${rho > 0 ? "positiva" : "negativa"} (ρ ${rho.toLocaleString("it-IT")})`;
}

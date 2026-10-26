import type { AiStatus, LlmKeyStatus } from "@/api";
import { formatEur } from "@/lib/aiEstimate";
import { formatDateTimeIt } from "@/lib/dateIt";
import { countKeys, countsText, keyHealth } from "@/lib/keyStatus";

/** verify = keys saved but never checked; problem = a key is refused; off = optional and not in use */
export type ConnectionStatus = "connected" | "todo" | "verify" | "problem" | "off" | "manual" | "soon" | "unknown" | "restricted";
export type ConnectionTarget = "dati" | "report";
export type ConnectionManage = "brandwatch" | "feeds" | "ai-keys" | "brands" | "own-accounts";

export interface ConnectionItem {
  id: string;
  title: string;
  status: ConnectionStatus;
  /** one line about the current state */
  detail: string;
  /** what the connection feeds in the tool */
  feeds: string;
  /** page that manages it (undefined = nothing to open yet) */
  go?: ConnectionTarget;
  /** controls managed inside the Collegamenti page itself (opens "Gestisci") */
  manage?: ConnectionManage;
}
export interface ConnectionGroup { id: string; title: string; items: ConnectionItem[] }

/** null = the call failed or is still loading: the card says "stato non disponibile" instead of guessing */
export interface ConnectionInputs {
  bwToken: boolean | null;
  bwSync: { enabled: boolean; schedule: "daily" | "weekly"; last_synced_at: string | null; next_sync_at?: string | null } | null;
  sources: { enabled: boolean }[] | null;
  llmKeys: (Pick<LlmKeyStatus, "provider" | "label" | "configured"> & Partial<Pick<LlmKeyStatus, "auth" | "request">>)[] | null;
  defaultModel: string | null;
  /** AI switch of the organization; absent = unknown */
  aiEnabled?: boolean | null;
  /** absent or null = unknown */
  trackedBrands?: { name: string }[] | null;
  /** config "own_accounts"; absent or null = unknown */
  ownAccounts?: string[] | null;
  /** month spend and cap, when the AI status is known */
  aiStatus?: Pick<AiStatus, "spent_month_eur" | "cap_eur" | "keys_problem" | "keys_verified"> | null;
}

function brandwatch(i: ConnectionInputs, tz?: string): ConnectionItem {
  const feeds = "Mention, autori, canali e reach del social web listening";
  if (i.bwToken === null) return { id: "brandwatch", title: "Brandwatch API", status: "unknown", detail: "Stato non disponibile", feeds, manage: "brandwatch" };
  if (!i.bwToken) return { id: "brandwatch", title: "Brandwatch API", status: "todo", detail: "Nessun accesso salvato: premi Gestisci per salvarlo", feeds, manage: "brandwatch" };
  if (i.bwSync?.enabled) {
    const cadence = i.bwSync.schedule === "weekly" ? "settimanale" : "giornaliera";
    const last = formatDateTimeIt(i.bwSync.last_synced_at, tz) || "non ancora eseguita";
    const next = formatDateTimeIt(i.bwSync.next_sync_at, tz);
    return { id: "brandwatch", title: "Brandwatch API", status: "connected", detail: `Sincronizzazione ${cadence} attiva · ultima sincronizzazione ${last}${next ? ` · prossima ${next}` : ""}`, feeds, manage: "brandwatch" };
  }
  return { id: "brandwatch", title: "Brandwatch API", status: "connected", detail: "Accesso salvato · sincronizzazione automatica non attiva", feeds, manage: "brandwatch" };
}

const RESTRICTED_DETAIL = "Le gestiscono gli amministratori dell'organizzazione";

function feeds(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "feeds", title: "Feed RSS e GDELT", feeds: "Articoli e notizie raccolti in automatico", ...(isAdmin ? { manage: "feeds" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  if (i.sources === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  const n = i.sources.filter((s) => s.enabled).length;
  return n > 0 ? { ...base, status: "connected", detail: `${n} ${n === 1 ? "fonte attiva" : "fonti attive"}` } : { ...base, status: "off", detail: "Nessuna fonte automatica attiva" };
}

function brands(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "brands", title: "Brand tracciati", feeds: "Filtro per brand e confronto tra brand nelle analisi", ...(isAdmin ? { manage: "brands" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  const t = i.trackedBrands ?? null;
  if (t === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  if (t.length === 0) return { ...base, status: "off", detail: "Nessun brand: aggiungili o fatti proporre dai dati" };
  return { ...base, status: "connected", detail: `${t.length} brand: ${t.map((b) => b.name).join(", ")}` };
}

function ownAccounts(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "own-accounts", title: "Account del brand", feeds: "Filtri «Account del post» ed «Escludi i miei account»", ...(isAdmin ? { manage: "own-accounts" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  const a = i.ownAccounts ?? null;
  if (a === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  if (a.length === 0) return { ...base, status: "off", detail: "Nessun account: aggiungi quelli del brand" };
  return { ...base, status: "connected", detail: `${a.length} account: ${a.map((x) => `@${x}`).join(", ")}` };
}

function aiKeys(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "ai-keys", title: "Chiavi dei modelli AI", feeds: "Sintesi, temi, sentiment mancante, stima età e domande ai dati", ...(isAdmin ? { manage: "ai-keys" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  if (i.llmKeys === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  const saved = i.llmKeys.filter((k) => k.configured);
  const on = saved.map((k) => k.label);
  const c = countKeys(saved);
  if (i.aiStatus?.keys_problem && c.problem === 0) c.problem = 1; // the server knows of a refused key we cannot see
  const health = countsText(c);
  const keysPart = on.length > 0 ? `Chiavi: ${on.join(", ")}${health ? ` · ${health}` : ""}` : "nessuna chiave salvata";
  const status: ConnectionStatus = c.problem > 0 ? "problem" : on.length === 0 ? "todo" : c.verified > 0 ? "connected" : "verify";
  if (i.aiEnabled === false) {
    // the AI is optional: switched off it is "not in use", unless a saved key has a problem to fix
    return { ...base, status: status === "problem" ? "problem" : "off", detail: `AI spenta · ${keysPart}` };
  }
  if (on.length === 0) return { ...base, status: "todo", detail: "Nessuna chiave: le funzioni AI non partono" };
  const prefix = i.aiEnabled === true ? "AI accesa · " : "";
  const spent = i.aiEnabled === true && typeof i.aiStatus?.spent_month_eur === "number" ? i.aiStatus.spent_month_eur : null;
  const spend = spent === null ? "" : ` · speso questo mese: ${formatEur(spent)}${typeof i.aiStatus?.cap_eur === "number" ? ` su ${formatEur(i.aiStatus.cap_eur)}` : ""}`;
  return { ...base, status, detail: `${prefix}${keysPart}${spend}` };
}

/** The default model card follows the health of the key of its service (when the keys are known). */
function aiDefault(i: ConnectionInputs): ConnectionItem {
  const base = { id: "ai-default", title: "Modello predefinito", feeds: "Usato quando non scegli un modello" };
  if (!i.defaultModel) return { ...base, status: i.llmKeys === null ? "unknown" : "todo", detail: "Nessun modello disponibile" };
  const service = i.defaultModel.split("/")[0];
  const key = i.llmKeys?.find((k) => k.provider === service && k.configured);
  if (!key) return { ...base, status: "connected", detail: i.defaultModel };
  const h = keyHealth(key);
  if (h === "problem") return { ...base, status: "problem", detail: `${i.defaultModel} · la chiave di ${key.label} ha un problema` };
  if (h === "unverified") return { ...base, status: "verify", detail: `${i.defaultModel} · chiave di ${key.label} da verificare` };
  return { ...base, status: "connected", detail: `${i.defaultModel} · chiave di ${key.label} verificata` };
}

/** `timeZone` is for tests (default = the browser's zone). */
export function buildConnections(i: ConnectionInputs, isAdmin = false, timeZone?: string): ConnectionGroup[] {
  return [
    {
      id: "listening", title: "Social web listening", items: [
        brandwatch(i, timeZone),
        { id: "sprinklr", title: "Sprinklr", status: "manual", detail: "Import da file (export Excel o CSV)", feeds: "Mention e metriche dei canali social", go: "dati" },
        { id: "apify", title: "Apify e file JSON", status: "manual", detail: "Import da file (TikTok, LinkedIn e altri)", feeds: "Post e commenti raccolti con Apify", go: "dati" },
        feeds(i, isAdmin),
        ownAccounts(i, isAdmin),
        brands(i, isAdmin),
      ],
    },
    {
      id: "web", title: "Web analytics", items: [
        { id: "ga4", title: "Google Analytics 4", status: "soon", detail: "Collegamento diretto in arrivo", feeds: "Traffico del sito e confronto con le conversazioni social" },
        { id: "adobe", title: "Adobe Analytics", status: "soon", detail: "Collegamento diretto in arrivo", feeds: "Traffico del sito e confronto con le conversazioni social" },
        { id: "web-csv", title: "Import CSV delle sessioni", status: "soon", detail: "Servono data, sessioni, utenti e, se c'è, canale e pagina", feeds: "Pagine Traffico del sito e Social e sito a confronto" },
      ],
    },
    {
      id: "ai", title: "AI", items: [
        aiKeys(i, isAdmin),
        aiDefault(i),
      ],
    },
    {
      id: "out", title: "Uscite", items: [
        { id: "export", title: "Excel, CSV e PowerPoint", status: "connected", detail: "Disponibili dal Report completo", feeds: "Report e dati per il management", go: "report" },
        { id: "notify", title: "E-mail programmata, Slack e Teams", status: "soon", detail: "In arrivo", feeds: "Invio automatico di report e avvisi" },
      ],
    },
  ];
}

import type { AiStatus } from "@/api";
import { formatEur } from "@/lib/aiEstimate";

export type ConnectionStatus = "connected" | "todo" | "manual" | "soon" | "unknown" | "restricted";
export type ConnectionTarget = "dati" | "report";
export type ConnectionManage = "brandwatch" | "feeds" | "ai-keys" | "brands";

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
  llmKeys: { provider: string; label: string; configured: boolean }[] | null;
  defaultModel: string | null;
  /** AI switch of the organization; absent = unknown */
  aiEnabled?: boolean | null;
  /** absent or null = unknown */
  trackedBrands?: { name: string }[] | null;
  /** month spend and cap, when the AI status is known */
  aiStatus?: Pick<AiStatus, "spent_month_eur" | "cap_eur"> | null;
}

function day(iso: string | null | undefined): string {
  return iso ? iso.slice(0, 10) : "";
}

function brandwatch(i: ConnectionInputs): ConnectionItem {
  const feeds = "Mention, autori, canali e reach del social web listening";
  if (i.bwToken === null) return { id: "brandwatch", title: "Brandwatch API", status: "unknown", detail: "Stato non disponibile", feeds, manage: "brandwatch" };
  if (!i.bwToken) return { id: "brandwatch", title: "Brandwatch API", status: "todo", detail: "Nessun accesso salvato: premi Gestisci per salvarlo", feeds, manage: "brandwatch" };
  if (i.bwSync?.enabled) {
    const cadence = i.bwSync.schedule === "weekly" ? "settimanale" : "giornaliera";
    return { id: "brandwatch", title: "Brandwatch API", status: "connected", detail: `Sincronizzazione ${cadence} attiva · ultima: ${day(i.bwSync.last_synced_at) || "non ancora eseguita"}${i.bwSync.next_sync_at ? ` · prossima: ${day(i.bwSync.next_sync_at)} ${i.bwSync.next_sync_at.slice(11, 16)} UTC` : ""}`, feeds, manage: "brandwatch" };
  }
  return { id: "brandwatch", title: "Brandwatch API", status: "connected", detail: "Accesso salvato · sincronizzazione automatica non attiva", feeds, manage: "brandwatch" };
}

const RESTRICTED_DETAIL = "Le gestiscono gli amministratori dell'organizzazione";

function feeds(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "feeds", title: "Feed RSS e GDELT", feeds: "Articoli e notizie raccolti in automatico", ...(isAdmin ? { manage: "feeds" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  if (i.sources === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  const n = i.sources.filter((s) => s.enabled).length;
  return n > 0 ? { ...base, status: "connected", detail: `${n} ${n === 1 ? "fonte attiva" : "fonti attive"}` } : { ...base, status: "todo", detail: "Nessuna fonte automatica attiva" };
}

function brands(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "brands", title: "Brand tracciati", feeds: "Filtro per brand e confronto tra brand nelle analisi", ...(isAdmin ? { manage: "brands" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  const t = i.trackedBrands ?? null;
  if (t === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  if (t.length === 0) return { ...base, status: "todo", detail: "Nessun brand: aggiungili o fatti proporre dall'AI" };
  return { ...base, status: "connected", detail: `${t.length} brand: ${t.map((b) => b.name).join(", ")}` };
}

function aiKeys(i: ConnectionInputs, isAdmin: boolean): ConnectionItem {
  const base = { id: "ai-keys", title: "Chiavi dei modelli AI", feeds: "Sintesi, temi, sentiment mancante, stima età e domande ai dati", ...(isAdmin ? { manage: "ai-keys" as const } : {}) };
  if (!isAdmin) return { ...base, status: "restricted", detail: RESTRICTED_DETAIL };
  if (i.llmKeys === null) return { ...base, status: "unknown", detail: "Stato non disponibile" };
  const on = i.llmKeys.filter((k) => k.configured).map((k) => k.label);
  if (i.aiEnabled === false) {
    return on.length > 0
      ? { ...base, status: "todo", detail: `AI spenta · chiavi: ${on.join(", ")}` }
      : { ...base, status: "todo", detail: "AI spenta · nessuna chiave salvata" };
  }
  const prefix = i.aiEnabled === true ? "AI accesa · " : "";
  const spent = i.aiEnabled === true && typeof i.aiStatus?.spent_month_eur === "number" ? i.aiStatus.spent_month_eur : null;
  const spend = spent === null ? "" : ` · speso questo mese: ${formatEur(spent)}${typeof i.aiStatus?.cap_eur === "number" ? ` su ${formatEur(i.aiStatus.cap_eur)}` : ""}`;
  return on.length > 0 ? { ...base, status: "connected", detail: `${prefix}Attivi: ${on.join(", ")}${spend}` } : { ...base, status: "todo", detail: "Nessuna chiave: le funzioni AI non partono" };
}

export function buildConnections(i: ConnectionInputs, isAdmin = false): ConnectionGroup[] {
  return [
    {
      id: "listening", title: "Social web listening", items: [
        brandwatch(i),
        { id: "sprinklr", title: "Sprinklr", status: "manual", detail: "Import da file (export Excel o CSV)", feeds: "Mention e metriche dei canali social", go: "dati" },
        { id: "apify", title: "Apify e file JSON", status: "manual", detail: "Import da file (TikTok, LinkedIn e altri)", feeds: "Post e commenti raccolti con Apify", go: "dati" },
        feeds(i, isAdmin),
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
        i.defaultModel
          ? { id: "ai-default", title: "Modello predefinito", status: "connected", detail: i.defaultModel, feeds: "Usato quando non scegli un modello" }
          : { id: "ai-default", title: "Modello predefinito", status: i.llmKeys === null ? "unknown" : "todo", detail: "Nessun modello disponibile", feeds: "Usato quando non scegli un modello" },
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

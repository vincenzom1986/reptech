/** Menu e navigazione: sezioni, gruppi, visibilità per ruolo, titoli (funzioni pure).
 *  Il capitolato fissa tre sezioni ad accesso separato per ruolo: Dashboard (tutti), Monitoraggio dei
 *  modelli e Interscambio Flussi (solo RepTech Supervisor, RF-WEB-RUO-OBB-002). */
import {
  ArrowDownToLine, ArrowUpFromLine, BarChart3, BookOpen, BrainCircuit, Building2, CalendarRange, ClipboardCheck,
  Database, FileText, FlaskConical, GitCompare, History, Home, MessageCircleQuestion, MessagesSquare,
  Newspaper, Scale, ScrollText, Tags, Users, Boxes, Archive, LifeBuoy, Wrench, Headset, IdCard, Mail,
} from "lucide-react";

export type Section =
  // progetti listening (nascosti senza FEATURE_LISTENING)
  | "dati" | "dashboard" | "temi" | "ask" | "report"
  // organizzazione
  | "settings" | "ai" | "rt-rdi"
  // Dashboard
  | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report"
  // Monitoraggio dei modelli
  | "rt-mon-play" | "rt-mon-bias" | "rt-mon-models"
  // Interscambio Flussi
  | "rt-inter-up" | "rt-inter-down"
  // Amministrazione (ex Configurazione)
  | "rt-cfg-help" | "rt-cfg-rules" | "rt-cfg-audit" | "rt-cfg-retention"
  // Requisiti di servizio: assistenza (tutti), flussi anagrafica/ruoli, avvisi di manutenzione, Help Desk, posta
  | "rt-support" | "rt-cfg-directory" | "rt-cfg-notices" | "rt-cfg-helpdesk" | "rt-cfg-mail";

export type Mode = "reptech" | "listening";
export type Icon = typeof Database;

export interface NavItem {
  id: Section; label: string; icon: Icon;
  /** sottogruppo dentro il gruppo (es. «Analisi») */
  sub?: string;
  /** voce dell'organizzazione: funziona anche senza spazio di lavoro */
  org?: boolean;
}
export interface NavGroupDef { id: "dashboard" | "monitor" | "inter" | "admin"; label: string; supervisor: boolean; items: NavItem[] }

export const GROUPS: NavGroupDef[] = [
  { id: "dashboard", label: "Dashboard", supervisor: false, items: [
    { id: "rt-home", label: "Home", icon: Home },
    { id: "rt-social", label: "Social e interazioni", icon: MessagesSquare, sub: "Analisi" },
    { id: "rt-news", label: "News", icon: Newspaper, sub: "Analisi" },
    { id: "rt-comp", label: "Confronto social/news", icon: GitCompare, sub: "Analisi" },
    { id: "rt-annual", label: "Vista annuale", icon: CalendarRange, sub: "Analisi" },
    { id: "rt-enti", label: "Enti vigilati", icon: Building2 },
    { id: "rt-report", label: "Report", icon: FileText },
    { id: "rt-support", label: "Assistenza", icon: LifeBuoy, org: true },
  ] },
  { id: "monitor", label: "Monitoraggio dei modelli", supervisor: true, items: [
    { id: "rt-mon-play", label: "Playground", icon: FlaskConical },
    // una sola voce: giri di Classificazione testi e valutazione del modello in produzione sul golden
    { id: "rt-rdi", label: "Valutazione su dataset", icon: ClipboardCheck, org: true },
    { id: "rt-mon-bias", label: "Bias", icon: Scale },
    { id: "rt-mon-models", label: "Modelli e retraining", icon: Boxes },
  ] },
  { id: "inter", label: "Interscambio Flussi", supervisor: true, items: [
    { id: "rt-inter-up", label: "Upload dizionari", icon: ArrowUpFromLine },
    { id: "rt-inter-down", label: "Download indicatori", icon: ArrowDownToLine },
  ] },
  { id: "admin", label: "Amministrazione", supervisor: true, items: [
    { id: "dati", label: "Acquisizione dati", icon: Database },
    { id: "settings", label: "Utenti e ruoli", icon: Users, org: true },
    { id: "rt-cfg-directory", label: "Anagrafica e ruoli da file", icon: IdCard, org: true },
    { id: "ai", label: "Modelli AI", icon: BrainCircuit, org: true },
    { id: "rt-cfg-help", label: "Help online", icon: BookOpen },
    { id: "rt-cfg-rules", label: "Controlli sui campi", icon: ScrollText },
    { id: "rt-cfg-notices", label: "Avvisi di manutenzione", icon: Wrench, org: true },
    { id: "rt-cfg-helpdesk", label: "Help Desk", icon: Headset, org: true },
    { id: "rt-cfg-mail", label: "Posta in uscita", icon: Mail, org: true },
    { id: "rt-cfg-audit", label: "Registro di sicurezza", icon: History },
    { id: "rt-cfg-retention", label: "Conservazione dei dati", icon: Archive },
  ] },
];

/** Menu dei progetti listening (vecchio prodotto). */
export const NAV_LISTENING: NavItem[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "dashboard", label: "Dashboard", icon: BarChart3 },
  { id: "temi", label: "Temi", icon: Tags },
  { id: "ask", label: "Chiedi ai dati", icon: MessageCircleQuestion },
  { id: "report", label: "Report", icon: FileText },
];

export function visibleGroups(supervisor: boolean): NavGroupDef[] {
  return GROUPS.filter((g) => supervisor || !g.supervisor);
}

export function groupOf(section: Section): NavGroupDef | undefined {
  return GROUPS.find((g) => g.items.some((i) => i.id === section));
}

function itemOf(section: Section): NavItem | undefined {
  return groupOf(section)?.items.find((i) => i.id === section);
}

/** Sezioni che non dipendono da uno spazio di lavoro. */
export function isOrgSection(section: Section): boolean {
  return itemOf(section)?.org === true || section === "settings" || section === "ai" || section === "rt-rdi";
}

/** La sezione si può aprire con questo ruolo e in questo spazio? (il backend applica comunque i permessi) */
export function allowed(section: Section, supervisor: boolean, mode: Mode): boolean {
  if (mode === "reptech") {
    const g = groupOf(section);
    return !!g && (supervisor || !g.supervisor);
  }
  if (section === "ai" || section === "rt-rdi") return supervisor;
  return section === "settings" || NAV_LISTENING.some((i) => i.id === section);
}

export function landing(mode: Mode): Section {
  return mode === "reptech" ? "rt-home" : "dati";
}

export function roleLabel(role: string | undefined): string {
  return role === "admin" || role === "owner" ? "RepTech Supervisor" : "RepTech User";
}

/** Nomi estesi delle pagine di Dashboard (quelli del capitolato). */
const DASHBOARD_TITLES: Partial<Record<Section, string>> = {
  "rt-home": "Home",
  "rt-social": "Social media e altre interazioni digitali",
  "rt-news": "News database",
  "rt-comp": "Comparativa social e news",
  "rt-enti": "Enti vigilati",
  "rt-annual": "Vista annuale",
  "rt-report": "Reportistica",
  "rt-support": "Assistenza",
};
const LISTENING_TITLES: Partial<Record<Section, string>> = {
  dati: "Dati", dashboard: "Dashboard", temi: "Temi", ask: "Chiedi ai dati", report: "Report",
  settings: "Impostazioni › Organizzazione", ai: "Impostazioni › Modelli AI", "rt-rdi": "Classificazione testi",
};

export function sectionTitle(section: Section, mode: Mode): string {
  if (mode === "listening") return LISTENING_TITLES[section] ?? section;
  const g = groupOf(section);
  if (!g) return LISTENING_TITLES[section] ?? section;
  if (g.id === "dashboard") return DASHBOARD_TITLES[section] ?? itemOf(section)!.label;
  return `${g.label} › ${itemOf(section)!.label}`;
}

/** Chiave dell'aiuto in linea: le voci nate dalle vecchie schede usano l'aiuto della sezione di prima. */
export function helpKey(section: Section): string {
  if (section.startsWith("rt-mon-") || section === "rt-rdi") return "rt-monitor";
  if (section.startsWith("rt-inter-")) return "rt-inter";
  if (section.startsWith("rt-cfg-")) return "rt-config";
  return section;
}

/** Progetto da aprire dopo un aggiornamento dell'elenco. Con listening spento contano solo i progetti
 *  RepTech: il primo è lo spazio di lavoro dell'organizzazione. */
export function nextWorkspace(
  current: number | null,
  projects: Array<{ id: number; kind?: "listening" | "reptech" }>,
  listening: boolean,
): number | null {
  const pool = listening ? projects : projects.filter((p) => p.kind === "reptech");
  if (current != null && pool.some((p) => p.id === current)) return current;
  return pool[0]?.id ?? null;
}

import { ArrowLeftRight, SlidersHorizontal, Building2, CalendarRange, Database, FileText, FlaskConical, GitCompare, Home, MessagesSquare, Newspaper, Plug, type LucideIcon } from "lucide-react";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings" | "collegamenti" | "sintesi" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "impatto" | "traffico" | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report" | "rt-monitor" | "rt-inter" | "rt-config";

export type NavItem = { id: Section; label: string; icon?: LucideIcon };
export type NavGroup = { id: string; label?: string; numbered: boolean; items: NavItem[] };

// "Social web listening": numbered VeraLab sections (no icons) plus Temi.
const LENS_NAV: NavItem[] = [
  { id: "sintesi", label: "Sintesi" },
  { id: "positivo", label: "Positivo" },
  { id: "neutro", label: "Neutro" },
  { id: "negativo", label: "Negativo" },
  { id: "conversazioni", label: "Conversazioni rilevanti" },
  { id: "community", label: "Community" },
  { id: "trend", label: "Trend e brand" },
  { id: "temi", label: "Temi" },
];
// The full report gathers the outputs of every area (listening now, web analytics when its data is connected).
const REPORT_NAV: NavItem[] = [{ id: "report", label: "Report completo", icon: FileText }];
const WEB_NAV: NavItem[] = [
  { id: "traffico", label: "Traffico del sito" },
  { id: "impatto", label: "Social e sito a confronto" },
];
const TOOLS_NAV: NavItem[] = [
  { id: "dati", label: "Dati", icon: Database },
  { id: "collegamenti", label: "Collegamenti", icon: Plug },
];

// RepTech (RF-WEB-DASH)
const NAV_REPTECH: NavItem[] = [
  { id: "rt-home", label: "Home", icon: Home },
  { id: "rt-social", label: "Social e interazioni", icon: MessagesSquare },
  { id: "rt-news", label: "News", icon: Newspaper },
  { id: "rt-comp", label: "Comparativa", icon: GitCompare },
  { id: "rt-enti", label: "Enti vigilati", icon: Building2 },
  { id: "rt-annual", label: "Vista annuale", icon: CalendarRange },
  { id: "rt-report", label: "Report", icon: FileText },
  { id: "dati", label: "Dati", icon: Database },
];
// RF-WEB-RUO-OBB-002: supervisor only
const NAV_REPTECH_SUPERVISOR: NavItem[] = [
  { id: "rt-monitor", label: "Monitoraggio modelli", icon: FlaskConical },
  { id: "rt-inter", label: "Interscambio flussi", icon: ArrowLeftRight },
  { id: "rt-config", label: "Configurazione", icon: SlidersHorizontal },
];

export function navGroups(kind: "listening" | "reptech", supervisor: boolean): NavGroup[] {
  if (kind === "reptech") {
    return [{ id: "reptech", numbered: true, items: [...NAV_REPTECH, ...(supervisor ? NAV_REPTECH_SUPERVISOR : [])] }];
  }
  return [
    { id: "listening", label: "Social web listening", numbered: true, items: LENS_NAV },
    { id: "web", label: "Web analytics", numbered: true, items: WEB_NAV },
    { id: "report", label: "Report", numbered: false, items: REPORT_NAV },
    { id: "tools", label: "Strumenti", numbered: false, items: TOOLS_NAV },
  ];
}

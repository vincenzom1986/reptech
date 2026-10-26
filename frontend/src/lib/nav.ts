import { ArrowLeftRight, SlidersHorizontal, Building2, CalendarRange, Database, FileText, FlaskConical, GitCompare, Home, MessagesSquare, Newspaper, Plug, type LucideIcon } from "lucide-react";

export type Section = "dati" | "dashboard" | "temi" | "ask" | "report" | "settings" | "collegamenti" | "sintesi" | "sentiment" | "positivo" | "neutro" | "negativo" | "conversazioni" | "community" | "trend" | "impatto" | "traffico" | "rt-home" | "rt-social" | "rt-news" | "rt-comp" | "rt-enti" | "rt-annual" | "rt-report" | "rt-monitor" | "rt-inter" | "rt-config";

/** tab of the Sentiment page (same keys as the lens sentiment) */
export type SentimentTab = "positive" | "neutral" | "negative";
/** tabs of Conversazioni (Community is the last one) and of Temi e brand (Trend is the second one) */
export type ConversazioniTab = "rilevanti" | "risposte" | "media" | "promoter";
export type TemiTab = "temi" | "tempo";
/** the selected tab of every page with tabs; kept by App so it survives page changes */
export interface PageTabs { sentiment: SentimentTab; conversazioni: ConversazioniTab; temi: TemiTab }
export type TabbedSection = keyof PageTabs;
/** the tab a menu entry always opens on */
export const FIRST_TABS: PageTabs = { sentiment: "negative", conversazioni: "rilevanti", temi: "temi" };
/** tab labels, in order */
export const CONVERSAZIONI_TABS: { id: ConversazioniTab; label: string }[] = [
  { id: "rilevanti", label: "Post rilevanti" }, { id: "risposte", label: "Risposte" },
  { id: "media", label: "Media" }, { id: "promoter", label: "Promoter e detractor" },
];
export const TEMI_TABS: { id: TemiTab; label: string }[] = [{ id: "temi", label: "Temi" }, { id: "tempo", label: "Nel tempo e brand" }];

type TabOf = { [K in TabbedSection]: { section: K; tab: PageTabs[K] } }[TabbedSection];
// Old pages that are now tabs: kept as shortcuts that open the right page on the matching tab.
const ALIASES = {
  positivo: { section: "sentiment", tab: "positive" },
  neutro: { section: "sentiment", tab: "neutral" },
  negativo: { section: "sentiment", tab: "negative" },
  community: { section: "conversazioni", tab: "promoter" },
  trend: { section: "temi", tab: "tempo" },
} as const satisfies Partial<Record<Section, TabOf>>;
/** a page that can actually be shown (the old ids are only shortcuts) */
export type PageSection = Exclude<Section, keyof typeof ALIASES>;
export type ResolvedSection = TabOf | { section: Exclude<PageSection, TabbedSection>; tab?: undefined };

const isTabbed = (id: string): id is TabbedSection => id in FIRST_TABS;

/** Usage: const r = resolveSection("community") → { section: "conversazioni", tab: "promoter" }.
 *  A page with tabs (the menu entry) always opens on its first tab; an old id opens its page on the matching tab;
 *  any other id is returned as is, with no tab. */
export function resolveSection(id: Section): ResolvedSection {
  if (id in ALIASES) return ALIASES[id as keyof typeof ALIASES];
  if (isTabbed(id)) return { section: id, tab: FIRST_TABS[id] } as TabOf;
  return { section: id as Exclude<PageSection, TabbedSection> };
}

/** the tabs after a navigation: the page that `r` opens gets its tab, the others keep theirs */
export function withTab(tabs: PageTabs, r: ResolvedSection): PageTabs {
  return r.tab === undefined ? tabs : { ...tabs, [r.section]: r.tab };
}

export type NavItem = { id: Section; label: string; icon?: LucideIcon };
export type NavGroup = { id: string; label?: string; numbered: boolean; items: NavItem[] };

// "Social web listening": numbered VeraLab sections (no icons); Community and Trend are tabs of Conversazioni and Temi e brand.
const LENS_NAV: NavItem[] = [
  { id: "sintesi", label: "Sintesi" },
  { id: "sentiment", label: "Sentiment" },
  { id: "conversazioni", label: "Conversazioni" },
  { id: "temi", label: "Temi e brand" },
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

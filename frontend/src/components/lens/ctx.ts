import type { LensFilters, LensPayload, LensRow, PrevWindow } from "@/lib/lens";
import type { PageTabs, TabbedSection } from "@/lib/nav";

export type { ConversazioniTab, PageTabs, SentimentTab, TabbedSection, TemiTab } from "@/lib/nav";

export type LensSection = "sintesi" | "sentiment" | "conversazioni" | "temi" | "impatto" | "traffico" | "report";
/** where `go` can jump: a page, or an old page id that is now a tab (a shortcut to that page on that tab) */
export type LensTarget = LensSection | "positivo" | "neutro" | "negativo" | "community" | "trend";
/** select the tab of a page (e.g. setTab("conversazioni", "promoter")) */
export type SetTab = <K extends TabbedSection>(section: K, tab: PageTabs[K]) => void;

/** everything a section needs; built by LensWorkspace */
export interface SectionCtx {
  projectId: number;
  payload: LensPayload;
  /** rows after the global filters */
  rows: LensRow[];
  /** the equal-length window before the selected one (for the "vs periodo precedente" deltas) */
  prev: PrevWindow;
  filters: LensFilters;
  /** open the right-hand drawer with these rows */
  drill: (title: string, rows: LensRow[]) => void;
  /** reload the compact rows without leaving the page (e.g. after the themes changed) */
  reload?: () => void;
  /** jump to another page (e.g. "temi" to generate the themes, "dati" to import, "negativo" for Sentiment · Negativo) */
  go: (target: LensTarget | "dati" | "settings" | "brands" | "collegamenti") => void;
  /** selected tab of every page with tabs (Sentiment, Conversazioni, Temi e brand); kept by App so it survives page changes */
  tabs: PageTabs;
  setTab: SetTab;
}

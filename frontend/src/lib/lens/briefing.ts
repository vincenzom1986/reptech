import { navGroups, type ConversazioniTab, type PageTabs, type TabbedSection } from "../nav";
import type { Insight, InsightKind, InsightSection } from "./insights";

/** Conversazioni: the Insight sentences of each tab (no sentence shows on two tabs; Promoter e detractor = community) */
export const CONV_TAB_INSIGHTS = {
  rilevanti: "rilevanti", risposte: "risposte", media: "media", promoter: "community",
} as const satisfies Record<ConversazioniTab, InsightSection>;

/** where «Vai alla sezione» leads: an existing page id or shortcut, plus the Conversazioni tab when it is not the first */
export interface BriefTarget {
  go: "sintesi" | "negativo" | "positivo" | "neutro" | "conversazioni" | "community" | "temi" | "trend";
  tab?: ConversazioniTab;
}
/** Usage: openTarget(item.target, ctx.go, ctx.setTab) — what «Vai alla sezione» does: go to the page (or shortcut);
 *  for a Conversazioni tab other than the first, select it right after (go("conversazioni") opens the first tab,
 *  both updates run in the same click and the later one wins). */
export function openTarget(
  t: BriefTarget, go: (target: BriefTarget["go"]) => void,
  setTab: <K extends TabbedSection>(section: K, tab: PageTabs[K]) => void,
): void {
  go(t.go);
  if (t.go === "conversazioni" && t.tab) setTab("conversazioni", t.tab);
}

export interface BriefItem { id: "sintesi" | "sentiment" | "conversazioni" | "temi"; label: string; insight: Insight; target: BriefTarget }

/** a note about missing data, not an insight: never the headline of a section */
const NOT_A_HEADLINE: InsightKind[] = ["senza-precedente"];
const headline = (l: Insight[] | undefined): Insight | undefined => l?.find((i) => i.kind && !NOT_A_HEADLINE.includes(i.kind));

type Source = [Insight[] | undefined, BriefTarget];

/** Usage: inBrief(autoInsights(...), themeInsights(...)) → one line per section of the menu (Sintesi, Sentiment,
 *  Conversazioni, Temi e brand): the first real sentence of its Insight boxes, in the order the page shows them, with
 *  the place it comes from. A section with no sentence is left out (state messages such as "Nessuna mention…" are not lines). */
export function inBrief(all: Record<InsightSection, Insight[]>, themes: Insight[]): BriefItem[] {
  const label = new Map(navGroups("listening", false)[0].items.map((i) => [i.id, i.label]));
  const sources: [BriefItem["id"], Source[]][] = [
    ["sintesi", [[all.sintesi, { go: "sintesi" }]]],
    // Sentiment opens on Negativo
    ["sentiment", [[all.negativo, { go: "negativo" }], [all.positivo, { go: "positivo" }], [all.neutro, { go: "neutro" }]]],
    ["conversazioni", [
      [all.rilevanti, { go: "conversazioni", tab: "rilevanti" }], [all.risposte, { go: "conversazioni", tab: "risposte" }],
      [all.media, { go: "conversazioni", tab: "media" }], [all.community, { go: "community" }],
    ]],
    ["temi", [[themes, { go: "temi" }], [all.trend, { go: "trend" }]]],
  ];
  const out: BriefItem[] = [];
  for (const [id, list] of sources) {
    for (const [l, target] of list) {
      const insight = headline(l);
      if (insight) {
        out.push({ id, label: label.get(id) ?? id, insight, target });
        break;
      }
    }
  }
  return out;
}

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import type { LensPayload, LensRow } from "@/lib/lens/types";
import { FIRST_TABS } from "@/lib/nav";
import { sectionData } from "../filtersState";
import type { ConversazioniTab, PageTabs, SectionCtx, TemiTab } from "../ctx";
import { ConversazioniSection } from "./ConversazioniSection";
import { TemiSection } from "./TemiSection";
import { SECTION_COMPONENTS } from ".";

const days = { first: "2026-09-01", last: "2026-09-30" };
function ctxOf(rows: LensRow[], tabs: Partial<PageTabs> = {}, brands: string[] = []): SectionCtx {
  const payload: LensPayload = { rows, days, total: rows.length, undated: 0, themes: ["Prezzi"], brands, channels: ["Instagram"], parents: {}, owners: [], own_accounts: [] };
  return { projectId: 1, payload, rows, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go: () => {},
    tabs: { ...FIRST_TABS, ...tabs }, setTab: () => {} };
}
const rows = [
  row({ s: "neutral", q: true, a: "anna" }), row({ s: "positive", a: "bea", r: 50 }), row({ s: "negative", a: "carlo", media: true, dom: "giornale.it" }),
  row({ s: "positive", a: "bea", pr: ["Acme"] }),
];
const conv = (tab: ConversazioniTab, rs = rows, brands: string[] = []) => renderToStaticMarkup(<ConversazioniSection {...ctxOf(rs, { conversazioni: tab }, brands)} />);
const temi = (tab: TemiTab) => renderToStaticMarkup(<TemiSection {...ctxOf(rows, { temi: tab })} />);
const selectedTab = (h: string) => /role="tab"[^>]*aria-selected="true"[^>]*>([^<]+)</.exec(h)?.[1];

describe("Conversazioni", () => {
  it("four tabs in order; the selected one drives the panel", () => {
    const h = conv("rilevanti");
    expect([...h.matchAll(/role="tab"[^>]*>([^<]+)</g)].map((m) => m[1])).toEqual(["Post rilevanti", "Risposte", "Media", "Promoter e detractor"]);
    expect(selectedTab(h)).toBe("Post rilevanti");
    expect(h).toContain('role="tabpanel"');
  });
  it("Post rilevanti: contents with the most reach + the products scorecard (only with brands)", () => {
    expect(conv("rilevanti")).toContain("Contenuti con più reach");
    expect(conv("rilevanti")).not.toContain("Scorecard prodotti");
    expect(conv("rilevanti", rows, ["Acme"])).toContain("Scorecard prodotti");
    expect(conv("rilevanti")).not.toContain("Copertura media");
  });
  it("Risposte: conversation per post + «Domande degli utenti» (moved from Sentiment · Neutro, same condition)", () => {
    const h = conv("risposte");
    expect(selectedTab(h)).toBe("Risposte");
    expect(h).toContain("Post che generano più conversazione");
    expect(h).toContain("Domande degli utenti");
    // a question flag on a non-neutral row only: no table
    expect(conv("risposte", [row({ s: "negative", q: true }), row({ s: "neutral" })])).not.toContain("Domande degli utenti");
  });
  it("Media: media coverage only", () => {
    const h = conv("media");
    expect(h).toContain("Copertura media (news, blog, forum)");
    expect(h).toContain("giornale.it");
    expect(h).not.toContain("Contenuti con più reach");
  });
  it("Promoter e detractor: the old Community page", () => {
    const h = conv("promoter");
    expect(h).toContain("Promoter");
    expect(h).toContain("Detractor");
    expect(h).toContain("@bea");
    // "Chi parla" (age and gender) loads on its own: the first render is the loading state
    expect(h).toContain(">Chi parla</h2>");
    expect(h).toContain("Carico età e genere degli autori…");
    expect(h).not.toContain("Contenuti con più reach");
  });
});

describe("Temi e brand", () => {
  it("two tabs: Temi and Nel tempo e brand", () => {
    const h = temi("temi");
    expect([...h.matchAll(/role="tab"[^>]*>([^<]+)</g)].map((m) => m[1])).toEqual(["Temi", "Nel tempo e brand"]);
    expect(selectedTab(h)).toBe("Temi");
    expect(h).not.toContain("Andamento per mese");
  });
  it("Nel tempo e brand: the old Trend page (brands, months)", () => {
    const h = temi("tempo");
    expect(selectedTab(h)).toBe("Nel tempo e brand");
    for (const t of ["Brand più citati", "Andamento per mese", "Nessun brand: aggiungine uno per confrontarli."]) expect(h).toContain(t);
  });
  it("Nel tempo e brand: brand radars only with brand mentions and themes; empty state without themes", () => {
    const tempo = (brands: string[], themes: string[]) => {
      const c = ctxOf(rows, { temi: "tempo" }, brands);
      return renderToStaticMarkup(<TemiSection {...{ ...c, payload: { ...c.payload, themes } }} />);
    };
    expect(tempo([], ["Prezzi"])).not.toContain("Posizionamento dei brand sui temi");
    const noThemes = tempo(["Acme"], []);
    expect(noThemes).toContain("Per posizionare i brand servono i temi: creali dalla scheda Temi.");
    const ok = tempo(["Acme"], ["Prezzi"]);
    expect(ok).toContain("Posizionamento dei brand sui temi");
    expect(ok).not.toContain("servono i temi");
    // order: after «Brand più citati», before «Andamento per mese»
    expect(ok.indexOf("Brand più citati")).toBeLessThan(ok.indexOf("Posizionamento dei brand sui temi"));
    expect(ok.indexOf("Posizionamento dei brand sui temi")).toBeLessThan(ok.indexOf("Andamento per mese"));
  });
});

describe("Temi e brand: Tema filter and ThemesPanel", () => {
  const trows = [row({ t: ["Prezzi"], s: "negative" }), row({ t: ["Servizio"], s: "positive" }), row({ t: ["Servizio"], s: "neutral" })];
  // the ctx LensWorkspace builds: rows/prev/filters from sectionData with the Tema hidden only on the Temi tab
  const render = (tab: TemiTab, theme: string) => {
    const base = ctxOf(trows, { temi: tab });
    const d = sectionData(trows, { ...base.filters, theme }, days, tab === "temi");
    return renderToStaticMarkup(<TemiSection {...base} rows={d.rows} prev={d.prev} filters={d.filters} />);
  };
  it("Temi tab: a Tema picked on another tab changes nothing (rows and Insight ignore it)", () => {
    expect(render("temi", "Prezzi")).toBe(render("temi", ""));
  });
  it("Nel tempo e brand: the Tema applies", () => {
    expect(render("tempo", "Prezzi")).not.toBe(render("tempo", ""));
  });
  it("ThemesPanel is mounted only on the Temi tab", () => {
    expect(render("temi", "")).toContain("Caricamento temi…");
    const h = render("tempo", "");
    expect(h).not.toContain("Caricamento temi…");
    expect(h).toContain("Andamento per mese");
  });
});

describe("pages", () => {
  it("Community and Trend are no longer pages of their own", () => {
    expect(Object.keys(SECTION_COMPONENTS)).toEqual(["sintesi", "sentiment", "conversazioni", "temi", "impatto", "traffico", "report"]);
  });
});

it("clips the hidden screen-reader table of each brand radar inside its card (no page-wide horizontal scroll)", async () => {
  const { readFileSync } = await import("node:fs");
  const src = readFileSync(new URL("./BrandRadarCard.tsx", import.meta.url), "utf8");
  expect(src).toMatch(/className="relative min-w-0 overflow-hidden/);
});

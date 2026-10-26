import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import type { LensPayload, LensRow } from "@/lib/lens/types";
import { FIRST_TABS } from "@/lib/nav";
import type { SectionCtx, SentimentTab } from "../ctx";
import { SentimentSection } from "./SentimentSection";
import { SintesiSection } from "./SintesiSection";

const days = { first: "2026-09-01", last: "2026-09-30" };
function ctxOf(rows: LensRow[], tab: SentimentTab = "negative", go: SectionCtx["go"] = () => {}): SectionCtx {
  const payload: LensPayload = { rows, days, total: rows.length, undated: 0, themes: ["Prezzi"], brands: [], channels: ["Instagram"], parents: {}, owners: [], own_accounts: [] };
  return { projectId: 1, payload, rows, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go, tabs: { ...FIRST_TABS, sentiment: tab }, setTab: () => {} };
}
const rows = [
  row({ s: "negative", t: ["Prezzi"], media: true }), row({ s: "negative" }),
  row({ s: "neutral", q: true }), row({ s: "neutral" }), row({ s: "positive", i: 3 }),
];
const pressed = (h: string) => (h.match(/aria-pressed="true"[^>]*aria-label="([^"]+)"|aria-label="([^"]+)"[^>]*aria-pressed="true"/) ?? []).slice(1).find(Boolean);

describe("SentimentSection", () => {
  it("Negativo tab: balance bar on top as a toggle, the negative content once, «Negative da media»", () => {
    const h = renderToStaticMarkup(<SentimentSection {...ctxOf(rows, "negative")} />);
    expect(pressed(h)).toBe("Negativo: 2 mention, 40%");
    expect(h.indexOf('aria-label="Scegli il sentiment"')).toBeLessThan(h.indexOf("Temi nel negativo"));
    // one named container only, and the toggle points at the content region
    expect(h).not.toContain("Bilancia del sentiment");
    const id = /aria-controls="([^"]+)"/.exec(h)?.[1];
    expect(id).toBeTruthy();
    expect(h).toContain(`id="${id}" role="region"`);
    for (const t of ["Temi nel negativo", "Canali nel negativo", "Negative per giorno", "Mention negative a maggiore impatto", "Negative da media"]) expect(h).toContain(t);
    expect(h).toContain('aria-label="Cerca nelle mention negative"');
    expect(h).not.toContain("Domande degli utenti");
    expect(h).not.toContain("nel positivo");
  });
  it("Neutro tab keeps the questions tile; the «Domande degli utenti» table moved to Conversazioni · Risposte", () => {
    const h = renderToStaticMarkup(<SentimentSection {...ctxOf(rows, "neutral")} />);
    expect(pressed(h)).toBe("Neutro: 2 mention, 40%");
    expect(h).toContain("Domande / richieste info");
    expect(h).not.toContain("Domande degli utenti");
    expect(h).not.toContain("Negative da media");
  });
  it("Positivo tab: search on the table too", () => {
    const h = renderToStaticMarkup(<SentimentSection {...ctxOf(rows, "positive")} />);
    expect(h).toContain("Interazioni del positivo");
    expect(h).toContain('aria-label="Cerca nelle mention positive"');
  });

  it("questions tile: a question flag on a NON-neutral row does not count", () => {
    const onlyNeg = [row({ s: "negative", q: true }), row({ s: "neutral" })];
    const h = renderToStaticMarkup(<SentimentSection {...ctxOf(onlyNeg, "neutral")} />);
    expect(h).not.toContain("Domande / richieste info");
  });
  it("Neutro: the change vs the previous window is neither good nor bad (grey, on the tile and on the bar)", () => {
    const prevRows = [row({ s: "neutral" }), row({ s: "neutral" }), row({ s: "neutral" }), row({ s: "neutral" })];
    const h = renderToStaticMarkup(<SentimentSection {...ctxOf(rows, "neutral")} prev={{ rows: prevRows, from: "a", to: "b", has: true }} />);
    expect(h).toContain("Neutro: 2 mention, 40%, meno 2 rispetto al periodo precedente");
    expect(h).toMatch(/text-muted-foreground">▼ 2</);
    expect(h).not.toMatch(/text-(pos|neg)">▼ 2</);
  });
  it("deltas vs the previous window on the tiles and the bar; Negativo: fewer is good", () => {
    const c = ctxOf(rows, "negative");
    const prevRows = [row({ s: "negative" }), row({ s: "negative" }), row({ s: "negative" }), row({ s: "positive" })];
    const h = renderToStaticMarkup(<SentimentSection {...c} prev={{ rows: prevRows, from: "a", to: "b", has: true }} />);
    expect(h).toContain("Negativo: 2 mention, 40%, meno 1 rispetto al periodo precedente");
    expect(h).toMatch(/text-pos">▼ 1</);
  });
});

describe("SintesiSection", () => {
  it("four tiles and the balance bar; no Positive/Negative tiles, no donut", () => {
    const h = renderToStaticMarkup(<SintesiSection {...ctxOf(rows)} />);
    expect(h).toContain("Bilancia del sentiment");
    expect(h).not.toContain("Distribuzione del sentiment");
    expect(h).not.toContain(">Positive<");
    expect(h).not.toContain(">Negative<");
    expect(h).toContain('aria-label="Negativo: 2 mention, 40%. Apri Sentiment"');
    expect(h).not.toContain("aria-pressed");
    expect(h).toContain("Sentiment per tema");
    expect(h).toContain("Mention per canale");
  });
});

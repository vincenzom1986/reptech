import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { LineChart } from "./LineChart";
import { ThemePriority } from "./ThemePriority";
import { BrandRadarCard } from "./sections/BrandRadarCard";
import { SENT_CHIP_BG, SENT_CHIP_TEXT } from "./colors";
import { NEW_TAB, parentLinkLabel, postLinkLabel } from "./drawerLogic";
import { linkCell, openLinkName } from "./sections/convCommon";
import { OPEN_LINK, mentionDrill } from "./sections/common";
import { WhoSpeaksView, whoStatusText } from "./sections/WhoSpeaksCard";
import { askStatusText } from "@/components/ask/AskPanel";
import { ModelSelect } from "@/components/ai/ModelSelect";
import { themePriority } from "@/lib/lens/themeMap";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import type { ReactElement } from "react";

const noop = () => {};
const tableOf = (h: string) => h.slice(h.indexOf("<table"));
const zeroStops = (h: string) => (h.match(/tabindex="0"/g) ?? []).length;
const minusStops = (h: string) => (h.match(/tabindex="-1"/g) ?? []).length;

describe("chart tables: one Tab stop, arrows inside (roving focus)", () => {
  it("LineChart: one day button in the Tab order, the others reachable with the arrows; the caption says how", () => {
    const days = { first: "2026-10-01", last: "2026-10-04" };
    const rows = ["2026-10-01", "2026-10-02", "2026-10-04"].map((d) => row({ d, s: "negative" }));
    const t = tableOf(renderToStaticMarkup(<LineChart rows={rows} filters={defaultFilters(days)} days={days} series={["negative"]} title="T" drill={noop} />));
    expect((t.match(/<button/g) ?? []).length).toBe(3);
    expect(zeroStops(t)).toBe(1);
    expect(minusStops(t)).toBe(2);
    expect(t).toMatch(/<caption>[^<]*<span class="sr-only">\. Con la tastiera/);
  });
  it("ThemePriority: one theme button in the Tab order", () => {
    const rs = [row({ t: ["Prezzi"], s: "negative" }), row({ t: ["Prezzi"] }), row({ t: ["Servizio"] })];
    const t = tableOf(renderToStaticMarkup(<ThemePriority data={themePriority(rs, ["Prezzi", "Servizio"])} drill={noop} />));
    expect(zeroStops(t)).toBe(1);
    expect(minusStops(t)).toBe((t.match(/<button/g) ?? []).length - 1);
  });
  it("BrandRadarCard: every table of a brand has exactly one Tab stop", () => {
    const themes = ["A", "B", "C"];
    const rs = themes.flatMap((t) => [row({ t: [t], pr: ["Acme"], s: "positive" }), row({ t: [t], pr: ["Acme"], s: "negative" })]);
    const h = renderToStaticMarkup(<BrandRadarCard rows={rs} brands={["Acme"]} themes={themes} drill={noop} />);
    const t = tableOf(h);
    expect((t.match(/<button/g) ?? []).length).toBe(9); // theme + positive + negative for 3 themes
    expect(zeroStops(t)).toBe(1);
  });
});

describe("links and controls have names that tell them apart", () => {
  it("drawer: the post link names author and channel and says it opens a new tab; visible text stays in the name", () => {
    const l = postLinkLabel({ a: "mario", p: "Instagram" });
    expect(l).toBe(`Apri il post di @mario su Instagram (${NEW_TAB})`);
    expect(l.toLowerCase().startsWith("apri il post")).toBe(true);
    expect(postLinkLabel({ a: "", p: "" })).toBe(`Apri il post di autore non indicato (${NEW_TAB})`);
    expect(parentLinkLabel({ a: "anna", owner: "veralab", parent: null })).toBe(`Apri il post commentato da @anna, di @veralab (${NEW_TAB})`);
  });
  it("table «apri» links carry the author in the accessible name", () => {
    expect(openLinkName("@mario")).toBe("Apri il post di @mario (si apre in una nuova scheda)");
    const h = renderToStaticMarkup(linkCell("https://x.test/p", "apri", "@mario") as ReactElement);
    expect(h).toContain('aria-label="Apri il post di @mario (si apre in una nuova scheda)"');
    expect(h).toContain(">apri</a>");
    const o = renderToStaticMarkup(OPEN_LINK("https://x.test/p", "@anna") as ReactElement);
    expect(o).toContain('aria-label="Apri il post di @anna');
  });
  it("mention rows of the same author stay distinguishable (the day is in the name)", () => {
    expect(mentionDrill(row({ p: "X", a: "mario", d: "2026-10-02" }))[0]).toBe("X · @mario · 02/10/2026");
    expect(mentionDrill(row({ p: "X", a: "", d: "2026-10-02" }))[0]).toBe("X · 02/10/2026");
  });
  it("ModelSelect takes its own accessible name (Report has two)", () => {
    const h = renderToStaticMarkup(<ModelSelect models={[]} model="" onModel={noop} label="Modello per le domande" />);
    expect(h).toContain('aria-label="Modello per le domande"');
    expect(renderToStaticMarkup(<ModelSelect models={[]} model="" onModel={noop} />)).toContain('aria-label="Modello"');
  });
});

describe("contrast of the drawer sentiment chip", () => {
  it("white text sits on the dark text tokens (white on --pos/--neg is below 4.5:1 at 11px)", () => {
    expect(SENT_CHIP_BG.positive).toBe("hsl(var(--pos-text))");
    expect(SENT_CHIP_BG.negative).toBe("hsl(var(--neg-text))");
    expect(SENT_CHIP_TEXT.positive).toBe("#fff");
    expect(SENT_CHIP_TEXT.neutral).toBe("hsl(var(--neu-text))");
  });
});

describe("live regions for results that arrive later", () => {
  it("Chi parla: the status region exists in every state and says when the data is ready", () => {
    expect(whoStatusText({ status: "loading" })).toBe("Carico età e genere degli autori…");
    expect(whoStatusText({ status: "error" })).toBe("");
    const ready = { status: "ready" as const, data: {
      age_breakdown: { bands: [], coverage: 0, eligible: 0, llm_count: 0 },
      gender_breakdown: { genders: [], coverage: 0, eligible: 0 },
    } } as unknown as Parameters<typeof whoStatusText>[0];
    expect(whoStatusText(ready)).toBe("Età e genere degli autori aggiornati.");
    const h = renderToStaticMarkup(<WhoSpeaksView state={{ status: "error" }} ignored={[]} />);
    expect(h).toMatch(/<p role="status" class="sr-only"><\/p>/);
  });
  it("Chiedi ai dati: announces while preparing and when the answer is ready", () => {
    expect(askStatusText(true, false)).toBe("Sto preparando la risposta…");
    expect(askStatusText(false, true)).toBe("Risposta pronta: la trovi sotto la domanda.");
    expect(askStatusText(false, false)).toBe("");
  });
});

describe("tables and notices", () => {
  it("DataTable is named after its title", async () => {
    const { DataTable } = await import("./DataTable");
    const h = renderToStaticMarkup(<DataTable head={["A"]} title="Promoter" drill={noop} rows={[["x"]]} />);
    expect(h).toContain('<table aria-label="Promoter"');
    expect(renderToStaticMarkup(<DataTable head={["A"]} drill={noop} rows={[["x"]]} />)).not.toContain("aria-label=\"\"");
  });
  it("closing the «senza tema» notice: the focus goes to the control before it", async () => {
    const { focusableBefore } = await import("./UntaggedNotice");
    const notice = { contains: (x: unknown) => x === close } as unknown as Element;
    const reset = { id: "reset" }, close = { id: "close" }, after = { id: "after" };
    const doc = { querySelectorAll: () => [reset, close, after] } as unknown as Document;
    expect(focusableBefore(notice, doc)).toBe(reset);
    const first = { contains: (x: unknown) => x === reset } as unknown as Element;
    expect(focusableBefore(first, doc)).toBeNull();
  });
});

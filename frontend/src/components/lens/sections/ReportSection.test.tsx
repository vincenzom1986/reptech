import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import { inBrief } from "@/lib/lens/briefing";
import { autoInsights } from "@/lib/lens/insights";
import type { LensPayload, LensRow } from "@/lib/lens/types";
import { FIRST_TABS } from "@/lib/nav";
import type { SectionCtx } from "../ctx";
import { InsightBox } from "../InsightBox";
import { InBrief, ReportLayout, ReportSection } from "./ReportSection";

const days = { first: "2026-09-01", last: "2026-09-30" };
function ctxOf(rows: LensRow[]): SectionCtx {
  const payload: LensPayload = { rows, days, total: rows.length, undated: 0, themes: ["Prezzi"], brands: [], channels: ["Instagram"], parents: {}, owners: [], own_accounts: [] };
  return { projectId: 1, payload, rows, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go: () => {},
    tabs: FIRST_TABS, setTab: () => {} };
}
const rows = [
  row({ d: "2026-09-05", s: "negative", t: ["Prezzi"], a: "bob" }), row({ d: "2026-09-05", s: "negative", t: ["Prezzi"], a: "bob" }),
  row({ d: "2026-09-06", s: "positive", t: ["Prezzi"], a: "ann", r: 40 }),
];
const count = (h: string, re: RegExp) => (h.match(re) ?? []).length;

describe("ReportSection", () => {
  const h = renderToStaticMarkup(<ReportSection {...ctxOf(rows)} />);
  it("order: In breve → Analisi dell'analista → Esportazioni; no full list of Insight per section", () => {
    const at = (t: string) => h.indexOf(t);
    expect(at("In breve")).toBeGreaterThanOrEqual(0);
    expect(at("In breve")).toBeLessThan(at("Analisi dell&#x27;analista"));
    expect(at("Analisi dell&#x27;analista")).toBeLessThan(at("Esportazioni"));
    expect(h).not.toContain("Insight automatici");
    // one line per section, with the new menu labels
    expect(count(h, /Vai alla sezione →/g)).toBe(4);
    for (const l of ["Sintesi:", "Sentiment:", "Conversazioni:", "Temi e brand:"]) expect(h).toContain(l);
  });
  it("one title and one card per block: no «Insight AI» nor «Esportazione» card inside", () => {
    expect(h).not.toContain("Insight AI");
    expect(h).not.toMatch(/>Esportazione</);
    expect(count(h, /Analisi dell&#x27;analista/g)).toBe(1);
    expect(count(h, />Esportazioni</g)).toBe(1);
    // the embedded panels keep their content: export buttons, generate button / empty state
    for (const t of ["Esporta Excel", "Esporta CSV", "Esporta PPTX", "Nessun insight ancora"]) expect(h).toContain(t);
    // every h2 of the page is distinct
    const titles = [...h.matchAll(/<h2[^>]*>([^<]+)</g)].map((m) => m[1]);
    expect(new Set(titles).size).toBe(titles.length);
  });
  it("«Chiedi ai dati» comes after «Esportazioni»", () => {
    const l = renderToStaticMarkup(<ReportLayout title="In breve" brief="B" analyst="A" exports="E" ask={<p>ASK</p>} />);
    expect(l.indexOf("Esportazioni")).toBeLessThan(l.indexOf("ASK"));
    expect(l.indexOf("In breve")).toBeLessThan(l.indexOf("Analisi dell&#x27;analista"));
  });
});

describe("InBrief", () => {
  const items = inBrief(autoInsights(rows, ctxOf(rows).prev, defaultFilters(days), days, {}), []);
  const h = renderToStaticMarkup(<InBrief items={items} drill={() => {}} open={() => {}} />);
  it("an empty state that says what to do", () => {
    expect(renderToStaticMarkup(<InBrief items={[]} drill={() => {}} open={() => {}} />)).toContain("allarga il periodo o azzerali");
  });
  it("a list-none <ul> keeps the list role", () => {
    expect(h).toMatch(/<ul role="list" class="[^"]*list-none/);
  });
  it("buttons have names with context, and are not nested", () => {
    expect(h).toContain('aria-label="Vai alla sezione Sintesi"');
    const names = [...h.matchAll(/aria-label="(Vedi le mention: [^"]+)"/g)].map((m) => m[1]);
    expect(names.length).toBeGreaterThan(0);
    expect(new Set(names).size).toBe(names.length);
    expect(names[0]).toMatch(/^Vedi le mention: Le negative superano/);
    expect(h).not.toMatch(/<button[^>]*>[^<]*<button/);
  });
});

describe("InsightBox", () => {
  it("«vedi mention →» is named by the start of its sentence (cut at 60 characters)", () => {
    const long = { parts: ["x".repeat(80)], rows: [row()] };
    const h = renderToStaticMarkup(<InsightBox insights={[long]} filters={defaultFilters(days)} drill={() => {}} />);
    expect(h).toContain(`aria-label="Vedi le mention: ${"x".repeat(60)}…"`);
  });
});

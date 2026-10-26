import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { row } from "@/lib/lens/fixtures";
import { defaultFilters } from "@/lib/lens/filters";
import { themePriority } from "@/lib/lens/themeMap";
import type { LensPayload, LensRow } from "@/lib/lens/types";
import { FIRST_TABS } from "@/lib/nav";
import { PAD, PH, PW, ThemePriority, bubbleRadius, negAxis, priorityLayout, prioritySummary, truncateName, volumeAxis } from "./ThemePriority";
import { CoThemes, cellStyle, coSentence } from "./CoThemes";
import { TemiSection } from "./sections/TemiSection";
import type { SectionCtx } from "./ctx";

const rows: LensRow[] = [
  ...Array.from({ length: 30 }, (_, i) => row({ t: ["Prezzi", ...(i < 10 ? ["Servizio"] : [])], s: i < 15 ? "negative" : "positive", r: 1000 })),
  ...Array.from({ length: 12 }, () => row({ t: ["Servizio"], s: "positive", r: 10 })),
  ...Array.from({ length: 5 }, (_, i) => row({ t: ["Consegna"], s: i < 3 ? "negative" : null })),
  row({ t: ["Rari"], s: "neutral" }),
];
const themes = ["Prezzi", "Servizio", "Consegna", "Rari"];

describe("priority geometry", () => {
  it("volume axis: linear with round ticks, log when the spread is ≥ 20×", () => {
    const lin = volumeAxis([3, 12, 30]);
    expect(lin.log).toBe(false);
    expect(lin.ticks[0].v).toBe(0);
    expect(lin.pos(lin.ticks[lin.ticks.length - 1].v)).toBe(1);
    const log = volumeAxis([2, 50_000]);
    expect(log.log).toBe(true);
    expect(log.ticks.map((t) => t.v)).toEqual([1, 10, 100, 1000, 10_000, 100_000]);
    expect(log.pos(1)).toBe(0);
    expect(log.pos(100_000)).toBe(1);
  });
  it("neg axis never above 100%, all-zero is safe", () => {
    const t = negAxis([1]).ticks;
    expect(t[t.length - 1].label).toBe("100%");
    expect(negAxis([0, 0]).pos(0)).toBe(0);
  });
  it("radius ∝ √reach, equal when no reach", () => {
    expect(bubbleRadius(0, 100)).toBe(6);
    expect(bubbleRadius(100, 100)).toBe(22);
    expect(bubbleRadius(25, 100)).toBe(14);
    expect(bubbleRadius(5, 0)).toBe(9);
  });
  it("bubbles inside the plot, labels inside and never overlapping, no NaN", () => {
    const many = Array.from({ length: 14 }, (_, k) => Array.from({ length: k + 1 }, (_, i) => row({ t: [`Un tema dal nome lungo ${k}`], s: i % 2 ? "negative" : "positive", r: k * 10 }))).flat();
    const L = priorityLayout(themePriority(many, Array.from({ length: 14 }, (_, k) => `Un tema dal nome lungo ${k}`)));
    for (const b of L.bubbles) {
      const e = 1e-9;
      expect(b.cx - b.r).toBeGreaterThanOrEqual(PAD.l - e);
      expect(b.cx + b.r).toBeLessThanOrEqual(PW - PAD.r + e);
      expect(b.cy - b.r).toBeGreaterThanOrEqual(PAD.t - e);
      expect(b.cy + b.r).toBeLessThanOrEqual(PH - PAD.b + e);
      expect(Number.isFinite(b.cx) && Number.isFinite(b.cy)).toBe(true);
    }
    const boxes = L.bubbles.flatMap((b) => (b.label ? [b.label.box] : []));
    expect(boxes.length).toBeGreaterThan(0);
    expect(boxes.length).toBeLessThan(14);
    for (const b of boxes) { expect(b.x0).toBeGreaterThanOrEqual(PAD.l); expect(b.x1).toBeLessThanOrEqual(PW - PAD.r); }
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j];
      expect(a.x1 <= b.x0 || b.x1 <= a.x0 || a.y1 <= b.y0 || b.y1 <= a.y0).toBe(true);
    }
  });
  it("truncates long names", () => {
    expect(truncateName("Breve")).toBe("Breve");
    expect(truncateName("Un nome di tema davvero molto lungo")).toHaveLength(22);
  });
});

describe("ThemePriority markup", () => {
  const p = themePriority(rows, themes);
  const h = renderToStaticMarkup(<ThemePriority data={p} drill={() => {}} />);
  it("role=img with a summary label, quadrant corners, no keyboard control inside the svg", () => {
    expect(h).toContain('role="img"');
    expect(h).toContain(`aria-label="${prioritySummary(p).replace(/'/g, "&#x27;")}"`);
    for (const q of ["Da presidiare", "Da monitorare", "Punti di forza", "Di nicchia"]) expect(h).toContain(q);
    const svg = h.slice(h.indexOf("<svg"), h.indexOf("</svg>"));
    expect(svg).not.toContain("<button");
    expect(svg).not.toContain("tabindex");
    expect(h).not.toContain("NaN");
  });
  it("sr-only table with a button per theme, inside a relative overflow-hidden container", () => {
    expect(h).toMatch(/^<div class="relative min-w-0 overflow-hidden">/);
    expect(h).toContain('<table class="sr-only');
    expect(h).toContain("<th scope=\"col\">% negative</th>");
    expect((h.match(/<button type="button"/g) ?? []).length).toBe(4);
    expect(h).toContain('aria-label="Prezzi: 30 mention, apri"');
  });
  it("summary names the largest theme to act on", () => {
    expect(prioritySummary(p)).toContain("Il tema più grande da presidiare è Prezzi (50% di mention negative)");
  });
});

describe("CoThemes", () => {
  it("list (default): select with a label, aria-pressed toggle, stacked bars and the sentence", () => {
    const h = renderToStaticMarkup(<CoThemes rows={rows} themes={themes} drill={() => {}} />);
    expect(h).toMatch(/<label for="([^"]+)"[^>]*>Quando si parla di<\/label><select id="\1"/);
    expect(h).toContain('aria-pressed="true"');
    expect(h).toMatch(/aria-pressed="true"[^>]*>Elenco</);
    expect(h).toMatch(/aria-pressed="false"[^>]*>Matrice</);
    // default = largest theme (Prezzi); Servizio shares 10 of its 30 mentions
    expect(h).toContain("il 33% delle mention su Prezzi parla anche di Servizio");
    expect(h).toContain('aria-label="Servizio: 10 mention in comune con Prezzi (0 positive, 0 neutre, 10 negative), apri"');
  });
  it("matrix: a real table with row/column headers, diagonal totals, cells as buttons", () => {
    const h = renderToStaticMarkup(<CoThemes rows={rows} themes={themes} drill={() => {}} initialView="matrix" />);
    expect(h).toContain("<table");
    expect(h).toContain('<caption class="sr-only">');
    expect((h.match(/scope="col"/g) ?? []).length).toBe(4);
    expect((h.match(/scope="row"/g) ?? []).length).toBe(4);
    expect(h).toContain("Prezzi e Servizio: 10 mention in comune, 100% negative, apri");
    expect(h).toContain("Prezzi: 30 mention in tutto");
    expect(h).not.toContain("<select");
  });
  it("matrix note says how many themes are left out", () => {
    const big = Array.from({ length: 16 }, (_, k) => row({ t: [`T${k}`, "T0"] }));
    const h = renderToStaticMarkup(<CoThemes rows={big} themes={Array.from({ length: 16 }, (_, k) => `T${k}`)} drill={() => {}} initialView="matrix" />);
    expect(h).toContain("Mostrati i 14 temi con più mention (altri 2 esclusi).");
  });
  it("cell colour: red from 40% negatives, grey below, transparent when empty", () => {
    expect(cellStyle(10, 0.4, 10).background).toContain("--neg");
    expect(cellStyle(10, 0.39, 10).background).toContain("--foreground");
    expect(cellStyle(0, 0, 10).background).toBe("transparent");
    expect(cellStyle(10, 1, 10).color).toBe("#fff");
  });
  it("sentence below 1%", () => {
    expect(coSentence({ theme: "B", shared: 1, pos: 0, neu: 0, neg: 0, shareOfTheme: 0.004, rows: [] }, "A")).toBe("meno dell'1% delle mention su A parla anche di B");
  });
});

describe("Temi tab", () => {
  const days = { first: "2026-09-01", last: "2026-09-30" };
  const ctxOf = (rs: LensRow[], ts: string[]): SectionCtx => {
    const payload: LensPayload = { rows: rs, days, total: rs.length, undated: 0, themes: ts, brands: [], channels: ["Instagram"], parents: {}, owners: [], own_accounts: [] };
    return { projectId: 1, payload, rows: rs, prev: { rows: [], from: "", to: "", has: false }, filters: defaultFilters(days), drill: () => {}, go: () => {},
      tabs: { ...FIRST_TABS, temi: "temi" }, setTab: () => {} };
  };
  it("with ≥3 themes: Insight → Priorità → Temi che viaggiano insieme → themes panel", () => {
    const h = renderToStaticMarkup(<TemiSection {...ctxOf(rows, themes)} />);
    const i = [h.indexOf('aria-label="Insight"'), h.indexOf("Priorità dei temi"), h.indexOf("Temi che viaggiano insieme"), h.indexOf("Caricamento temi…")];
    expect(i.every((x) => x >= 0)).toBe(true);
    expect([...i].sort((a, b) => a - b)).toEqual(i);
    expect(h).toContain("I confini sono le mediane dei temi mostrati");
  });
  it("fewer than 3 themes with mentions (or no themes): no maps, the panel stays", () => {
    for (const [rs, ts] of [[rows, ["Prezzi", "Servizio", "Assente"]], [rows, []]] as [LensRow[], string[]][]) {
      const h = renderToStaticMarkup(<TemiSection {...ctxOf(rs, ts)} />);
      expect(h).not.toContain("Priorità dei temi");
      expect(h).not.toContain("Temi che viaggiano insieme");
      expect(h).toContain("Caricamento temi…");
    }
  });
  it("the themes panel no longer mounts the network graph nor the bubble chart", () => {
    const src = readFileSync(new URL("../themes/ThemesPanel.tsx", import.meta.url), "utf8");
    expect(src).not.toMatch(/ThemeNetwork|ThemeBubble|sottotemi/);
    expect(src).not.toContain("rete");
  });
});

import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { LABEL_H, LABEL_W, Radar, axisAngle, labelLayout, radarPoint, truncateLabel } from "./Radar";
import { BrandRadarCard, BrandRadarNoThemes } from "./sections/BrandRadarCard";
import { row } from "@/lib/lens/fixtures";

const close = (p: [number, number], q: [number, number]) => { expect(p[0]).toBeCloseTo(q[0]); expect(p[1]).toBeCloseTo(q[1]); };

describe("radar geometry", () => {
  it("axis 0 points up, then clockwise", () => {
    close(radarPoint(0, 4, 10, 10, 100, 0, 0), [0, -100]);
    close(radarPoint(1, 4, 10, 10, 100, 0, 0), [100, 0]);
    close(radarPoint(2, 4, 10, 10, 100, 0, 0), [0, 100]);
    expect(axisAngle(3, 4)).toBeCloseTo(Math.PI);
  });
  it("0 = centre, max = full radius, over max clamped, max 0 safe", () => {
    close(radarPoint(1, 5, 0, 10, 100, 50, 60), [50, 60]);
    close(radarPoint(0, 3, 5, 10, 100, 0, 0), [0, -50]);
    close(radarPoint(0, 3, 30, 10, 100, 0, 0), [0, -100]);
    close(radarPoint(0, 3, 5, 0, 100, 7, 7), [7, 7]);
  });
  it("labels: anchored away from the centre and inside the viewBox, also with 12 long names", () => {
    const size = 320, W = size + 2 * LABEL_W, H = size + 2 * LABEL_H;
    expect(labelLayout(0, 4, 150, W / 2, H / 2, "x").anchor).toBe("middle");
    expect(labelLayout(1, 4, 150, W / 2, H / 2, "x").anchor).toBe("start");
    expect(labelLayout(3, 4, 150, W / 2, H / 2, "x").anchor).toBe("end");
    const boxes = Array.from({ length: 12 }, (_, i) => labelLayout(i, 12, size / 2, W / 2, H / 2, "Un nome di tema molto lungo davvero davvero").box);
    for (const b of boxes) {
      expect(b.x0).toBeGreaterThanOrEqual(0);
      expect(b.x1).toBeLessThanOrEqual(W);
      expect(b.y0).toBeGreaterThanOrEqual(0);
      expect(b.y1).toBeLessThanOrEqual(H);
    }
    // no two labels overlap
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j];
      expect(a.x1 <= b.x0 || b.x1 <= a.x0 || a.y1 <= b.y0 || b.y1 <= a.y0).toBe(true);
    }
  });
  it("truncates to 18 characters", () => {
    expect(truncateLabel("Breve")).toBe("Breve");
    expect(truncateLabel("Energie Rinnovabili e Ambiente")).toBe("Energie Rinnovabili e Ambie…");
    expect(truncateLabel("Politica Energetica")).toBe("Politica Energetica");
    expect(truncateLabel("Un nome di tema molto lungo davvero davvero")).toHaveLength(28);
  });
});

describe("Radar markup", () => {
  it("role=img with a label, no keyboard controls inside the svg, full name in <title>", () => {
    const h = renderToStaticMarkup(<Radar axes={["A", "B", "Un nome di tema molto lungo"]} max={10} ticks={[5, 10]} format={String} label="Acme radar"
      series={[{ name: "Positivo", color: "red", values: [1, 0, 5] }]} onPoint={() => {}} onAxis={() => {}} />);
    expect(h).toContain('role="img"');
    expect(h).toContain('aria-label="Acme radar"');
    expect(h).not.toContain('role="button"');
    expect(h).not.toContain("tabindex");
    expect(h).toContain("<title>Un nome di tema molto lungo</title>");
    expect(h).not.toContain("NaN");
  });
});

describe("BrandRadarCard", () => {
  const rows = [
    ...Array.from({ length: 5 }, () => row({ pr: ["Acme"], t: ["Prezzi"], s: "negative" })),
    row({ pr: ["Acme"], t: ["Servizio"], s: "positive" }), row({ pr: ["Beta"], t: ["App"], s: "positive" }),
  ];
  const themes = ["Prezzi", "Servizio", "App"];
  it("one radar per brand, toggle with aria-pressed (default %), sr-only table with buttons, note on multiple themes", () => {
    const h = renderToStaticMarkup(<BrandRadarCard rows={rows} brands={["Acme", "Beta", "Gamma"]} themes={themes} drill={() => {}} />);
    expect(h).toContain("Posizionamento dei brand sui temi");
    expect((h.match(/role="img"/g) ?? []).length).toBe(2);
    expect(h).toMatch(/aria-pressed="true"[^>]*>% sulle mention del brand</);
    expect(h).toMatch(/aria-pressed="false"[^>]*>Numero di mention</);
    expect(h).toContain('<table class="sr-only');
    for (const th of ["Tema", "Positive", "Negative", "Neutre", "Totale"]) expect(h).toContain(`<th>${th}</th>`);
    expect(h).toContain('aria-label="Acme · Prezzi · negative: 5, apri"');
    expect(h).toContain("può superare il 100%");
    expect(h).toContain("Nessuna mention nel periodo: Gamma.");
    expect(h).toContain("lg:grid-cols-2");
    expect(h).toContain("Nessun tema con mention positive · Più criticato su Prezzi: 100% negative su 5 mention del brand sul tema");
    // three series, the grey «all mentions» one first (underneath) with a light fill; legend in that order
    expect(h).toMatch(/fill="hsl\(var\(--neu-lens\)\)" fill-opacity="0.1"[^>]*stroke-width="1"/);
    expect(h.indexOf('fill-opacity="0.1"')).toBeLessThan(h.indexOf('fill="hsl(var(--pos))" fill-opacity="0.15"'));
    expect(h).toMatch(/Tutte le mention<\/span>.*Positivo<\/span>.*Negativo<\/span>/);
    expect(h).toContain("<th>% sulle mention del brand</th>");
    expect(h).toContain("sulle mention del brand su quel tema");
    // a theme with no mention of the brand is not clickable
    expect(h).not.toContain("App: 0 mention di Acme · clicca");
  });
  it("one brand: centred, no two-column grid", () => {
    const h = renderToStaticMarkup(<BrandRadarCard rows={rows} brands={["Acme"]} themes={themes} drill={() => {}} />);
    expect(h).not.toContain("lg:grid-cols-2");
    expect(h).toContain("mx-auto max-w-2xl");
  });
  it("fewer than 3 themes: a line of text, no radar", () => {
    const h = renderToStaticMarkup(<BrandRadarCard rows={rows} brands={["Acme"]} themes={["Prezzi"]} drill={() => {}} />);
    expect(h).not.toContain('role="img"');
    expect(h).toContain("Prezzi: 5 mention, 0 positive, 5 negative");
  });
  it("count mode via initialMode", () => {
    const h = renderToStaticMarkup(<BrandRadarCard rows={rows} brands={["Acme"]} themes={themes} drill={() => {}} initialMode="count" />);
    expect(h).toMatch(/aria-pressed="true"[^>]*>Numero di mention</);
    expect(h).not.toContain("può superare il 100%");
    expect(h).toContain("<th>Tutte le mention</th>");
  });
  it("no themes: empty state that points to the Temi tab", () => {
    const h = renderToStaticMarkup(<BrandRadarNoThemes onCreate={() => {}} />);
    expect(h).toContain("Per posizionare i brand servono i temi: creali dalla scheda Temi.");
  });
});

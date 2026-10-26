import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { BrandDiscoveryList } from "./BrandDiscoveryList";
import type { DiscoveredBrands } from "@/api";

const noop = () => {};
const res: DiscoveredBrands = { sample: 10000, exact: false, method: "statistical",
  brands: [{ name: "VeraLab", keywords: ["VeraLab"], mentions: 1234, channels: 3 }, { name: "Eni", keywords: ["Eni"], mentions: 12, channels: 1 }] };

describe("BrandDiscoveryList", () => {
  it("shows name, keywords, mention and channels, says it is computed without AI", () => {
    const h = renderToStaticMarkup(<BrandDiscoveryList result={res} picked={new Set([0])} onToggle={noop} onAdd={noop} onClose={noop} />);
    expect(h).toContain("Calcolato dai dati, senza AI · campione di 10.000 mention");
    expect(h).toContain("VeraLab");
    expect(h).toContain("1.234 mention del campione · 3 canali");
    expect(h).toContain("12 mention del campione · 1 canale");
    expect(h).toContain('aria-label="Scegli il brand Eni"');
    expect(h).not.toMatch(/<button[^>]*disabled=""[^>]*>Aggiungi/);
  });
  it("nothing ticked disables «Aggiungi»; empty result has a sentence", () => {
    const h = renderToStaticMarkup(<BrandDiscoveryList result={res} picked={new Set()} onToggle={noop} onAdd={noop} onClose={noop} />);
    expect(h).toMatch(/<button[^>]*disabled=""[^>]*>Aggiungi/);
    const e = renderToStaticMarkup(<BrandDiscoveryList result={{ ...res, exact: true, brands: [] }} picked={new Set()} onToggle={noop} onAdd={noop} onClose={noop} />);
    expect(e).toContain("Nessun brand ricorrente trovato nei dati.");
    expect(e).toContain("Calcolato dai dati, senza AI<");
  });
});

import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ThemeDiscoveryView, type DiscoveryViewProps } from "./ThemeDiscovery";
import { ThemeEditor } from "./ThemeEditor";
import { ThemesEmptyView } from "./ThemesParts";
import { toProposals } from "@/lib/discoverThemes";
import type { DiscoveredThemes } from "@/api";

const noop = () => {};
const result: DiscoveredThemes = {
  sample: 10000, exact: false, coverage_total: 4000, method: "statistical",
  themes: [{ name: "bolletta", keywords: ["bolletta", "costo"], coverage: 3600,
    subthemes: [{ name: "gas", keywords: ["gas", "metano"], coverage: 900 }] }],
};
const view = (over: Partial<DiscoveryViewProps> = {}) => renderToStaticMarkup(
  <ThemeDiscoveryView loading={false} error={null} result={null} proposals={[]} notice={null}
    on={{ discover: noop, act: noop, add: noop, close: noop }} {...over} />);

describe("ThemeDiscoveryView", () => {
  it("before running: the free button, no AI wording, a polite live region", () => {
    const h = view();
    expect(h).toContain("Scopri temi dai dati");
    expect(h).toContain('aria-live="polite"');
    expect(h.replace(/<[^>]+>/g, " ")).not.toMatch(/\bAI\b|LLM|provider/);
  });
  it("loading and error states are readable", () => {
    expect(view({ loading: true })).toContain("Analizzo i testi");
    expect(view({ error: "Progetto non trovato" })).toMatch(/role="alert"[^>]*>Non riesco a proporre temi: Progetto non trovato/);
  });
  it("results: method label with the sample, coverage, editable names, removable keywords, subthemes", () => {
    const h = view({ result, proposals: toProposals(result) });
    expect(h).toContain("Calcolato dai dati, senza AI · campione di 10.000 mention");
    expect(h).toContain("3.600 mention del campione");
    expect(h).toContain('value="bolletta"');
    expect(h).toContain("Togli la parola costo");
    expect(h).toContain("Sottotemi di bolletta");
    expect(h).toContain("Togli la parola metano");
    expect(h).toContain("Aggiungi all&#x27;editor");
    expect(h).toMatch(/aria-label="Scegli il tema bolletta"[^>]*checked=""|checked=""[^>]*aria-label="Scegli il tema bolletta"/);
    expect(h).toContain("Trovati 1 tema");
  });
  it("the add button is disabled with nothing ticked", () => {
    const proposals = toProposals(result).map((t) => ({ ...t, picked: false }));
    expect(view({ result, proposals })).toMatch(/<button[^>]*disabled=""[^>]*>Aggiungi all/);
  });
  it("is inside the theme editor and in the empty two-way state", () => {
    expect(renderToStaticMarkup(<ThemeEditor projectId={1} initial={null} onSaved={noop} onCancel={noop} />)).toContain("Scopri temi dai dati");
    const empty = renderToStaticMarkup(<ThemesEmptyView aiState="hidden" onManual={noop} onDiscover={noop} aiSlot={null} />);
    expect(empty).toContain("Scopri temi dai dati");
    expect(empty).toContain("Crea i temi a mano");
    const ready = renderToStaticMarkup(<ThemesEmptyView aiState="ready" onManual={noop} onDiscover={noop} aiSlot={<button>Genera con l&apos;AI</button>} />);
    expect(ready).toContain("Scopri temi dai dati");
  });
});

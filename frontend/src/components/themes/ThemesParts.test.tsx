import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ThemesEmptyView, ThemesMetaLine, ThemesRebuildingView, ThemesEditButton } from "./ThemesParts";
import { ThemeBuildDetails } from "./ThemeBuildInfo";
import type { Theme, ThemesMeta } from "@/api";

const noop = () => {};
const meta = (o: Partial<ThemesMeta> = {}): ThemesMeta => ({ generated_at: "2026-10-25T10:00:00", model: null, count: 2, focus: "emergent", ...o });
const themes = [{ id: "a", name: "Prezzi", keywords: ["costo"] }] as unknown as Theme[];

describe("ThemesEmptyView", () => {
  it("AI off, admin: manual button, no AI button, full sentence", () => {
    const h = renderToStaticMarkup(<ThemesEmptyView aiState="hint" onManual={noop} aiSlot={<button>Genera con l'AI</button>} />);
    expect(h).toContain("Crea i temi a mano");
    expect(h).not.toContain("Genera con l");
    expect(h).toContain("L&#x27;AI è spenta: puoi creare i temi a mano oppure accenderla in Collegamenti → Chiavi dei modelli AI.");
  });
  it("AI off, member: only the first half", () => {
    const h = renderToStaticMarkup(<ThemesEmptyView aiState="hidden" onManual={noop} aiSlot={null} />);
    expect(h).toContain("Crea i temi a mano");
    expect(h).toContain("L&#x27;AI è spenta: puoi creare i temi a mano.");
    expect(h).not.toContain("Collegamenti");
  });
  it("AI on: both paths, no off sentence", () => {
    const h = renderToStaticMarkup(<ThemesEmptyView aiState="ready" onManual={noop} aiSlot={<button>Genera con l'AI</button>} />);
    expect(h).toContain("Crea i temi a mano");
    expect(h).toContain("Genera con l");
    expect(h).not.toContain("è spenta");
  });
});

describe("ThemesMetaLine", () => {
  it("manual", () => {
    expect(renderToStaticMarkup(<ThemesMetaLine meta={meta({ source: "manual" })} />)).toContain("Creati a mano il 25/10/2026");
  });
  it("AI with model", () => {
    expect(renderToStaticMarkup(<ThemesMetaLine meta={meta({ source: "ai", model: "x/y" })} />)).toContain("Generati con l&#x27;AI · x/y · 25/10/2026");
  });
});

describe("ThemeBuildDetails", () => {
  it("manual text, with and without edited_from", () => {
    const a = renderToStaticMarkup(<ThemeBuildDetails meta={meta({ source: "manual" })} themes={themes} />);
    expect(a).toContain("Temi e parole chiave scelti a mano.");
    expect(a).not.toContain("Un modello AI");
    const b = renderToStaticMarkup(<ThemeBuildDetails meta={meta({ source: "manual", edited_from: 3 })} themes={themes} />);
    expect(b).toContain("Temi e parole chiave scelti a mano, partendo dalla mappa precedente.");
  });
  it("shows stored warnings instead of dropped keywords", () => {
    const h = renderToStaticMarkup(<ThemeBuildDetails meta={meta({ source: "manual", warnings: [{ theme_id: "a", keyword: "ai", code: "short" }] })} themes={themes} />);
    expect(h).toContain("Avvertenze");
    expect(h).toContain("«ai» è molto corta");
    expect(h).not.toContain("Parole chiave scartate");
  });
  it("AI taxonomy keeps the old wording", () => {
    const h = renderToStaticMarkup(<ThemeBuildDetails meta={meta({ source: "ai", model: "m" })} themes={themes} />);
    expect(h).toContain("Un modello AI");
    expect(h).toContain("Parole chiave scartate");
  });
});

describe("ThemesRebuildingView", () => {
  it("applying shows the status line", () => {
    const h = renderToStaticMarkup(<ThemesRebuildingView phase="applying" onRetry={noop} />);
    expect(h).toContain("Sto assegnando i temi alle mention");
    expect(h).toContain('role="status"');
  });
  it("timeout offers Riprova", () => {
    const h = renderToStaticMarkup(<ThemesRebuildingView phase="timeout" onRetry={noop} />);
    expect(h).toContain("Riprova");
    expect(h).toContain("ci sta mettendo troppo");
  });
});

describe("ThemesEditButton", () => {
  it("is labelled Modifica a mano", () => {
    expect(renderToStaticMarkup(<ThemesEditButton onClick={noop} />)).toContain("Modifica a mano");
  });
});

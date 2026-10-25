import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AskCardView } from "./AskCard";
import { readFileSync } from "node:fs";

const panel = <div data-testid="ask-panel">PANEL</div>;

describe("AskCardView", () => {
  it("hidden: no card at all", () => {
    expect(renderToStaticMarkup(<AskCardView state="hidden">{panel}</AskCardView>)).toBe("");
  });
  it("loading: nothing (no flash)", () => {
    expect(renderToStaticMarkup(<AskCardView state="loading">{panel}</AskCardView>)).toBe("");
  });
  it("hint: title (h2) and muted hint, no panel", () => {
    const html = renderToStaticMarkup(<AskCardView state="hint">{panel}</AskCardView>);
    expect(html).toContain("<h2");
    expect(html).toContain("Chiedi ai dati");
    expect(html).toContain("Disponibile con l&#x27;AI accesa (Collegamenti → Chiavi dei modelli AI)");
    expect(html).not.toContain("PANEL");
  });
  it("ready: title and the panel", () => {
    const html = renderToStaticMarkup(<AskCardView state="ready">{panel}</AskCardView>);
    expect(html).toContain("Chiedi ai dati");
    expect(html).toContain("PANEL");
  });
  it("Report subtitle is pinned", () => {
    const app = readFileSync("src/App.tsx", "utf8");
    expect(app).toContain('report: "Insight automatici del periodo, analisi dell\'analista e domande ai dati"');
  });
});

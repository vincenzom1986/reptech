import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { UntaggedNotice } from "./UntaggedNotice";

const h = (over = {}) => renderToStaticMarkup(<UntaggedNotice count={12500} pct={68} onUpdate={() => {}} onDismiss={() => {}} {...over} />);

describe("UntaggedNotice", () => {
  it("is a small tag: percentage, link to Temi, close button with a name", () => {
    const html = h();
    expect(html).toContain('role="status"');
    expect(html).toContain("68% senza tema");
    expect(html).toContain(">Vai a Temi<");
    expect(html).toContain('aria-label="Chiudi l&#x27;avviso sui temi"');
    expect(html).toContain('title="12.500 mention senza tema"');
  });
  it("the count is reachable text, and the close button is at least 24x24px", () => {
    const html = h();
    expect(html).toMatch(/class="sr-only"> \(12\.500 mention senza tema\)</);
    expect(html).toMatch(/h-6 w-6[^"]*"[^>]*aria-label="Chiudi|aria-label="Chiudi[^>]*class="[^"]*h-6 w-6/);
  });
  it("no nested interactive elements: only sibling buttons", () => {
    expect(h()).not.toMatch(/<button[^>]*>(?:(?!<\/button>).)*<button/);
  });
  it("while rebuilding: «Aggiorno i temi…» and no link", () => {
    const html = h({ rebuilding: true });
    expect(html).toContain("Aggiorno i temi…");
    expect(html).not.toContain("Vai a Temi");
  });
});

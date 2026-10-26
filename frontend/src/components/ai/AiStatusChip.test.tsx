import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AiStatusChipView } from "./AiStatusChip";

describe("AiStatusChipView", () => {
  it("nothing while the status is unknown", () => expect(renderToStaticMarkup(<AiStatusChipView model={null} onOpen={() => {}} />)).toBe(""));
  it("member: role=status plain text, no button", () => {
    const html = renderToStaticMarkup(<AiStatusChipView model={{ label: "AI accesa", tone: "on", href: false }} onOpen={() => {}} />);
    expect(html).toContain('role="status"');
    expect(html).toContain("AI accesa");
    expect(html).not.toContain("<button");
  });
  it("admin: the label is a button that opens the AI keys", () => {
    const html = renderToStaticMarkup(<AiStatusChipView model={{ label: "AI spenta", tone: "off", href: true }} onOpen={() => {}} />);
    expect(html).toContain('role="status"');
    expect(html).toContain("<button");
    expect(html).toContain("AI spenta");
    expect(html).toContain("Chiavi dei modelli AI");
  });
  it("warn tone uses the amber token", () => {
    const html = renderToStaticMarkup(<AiStatusChipView model={{ label: "AI accesa · tetto del mese raggiunto", tone: "warn", href: false }} onOpen={() => {}} />);
    expect(html).toContain("amber");
  });
  it("compact: short label, full text in title and for screen readers, admin keeps the button", () => {
    const m = { label: "AI accesa \u00b7 1,20 \u20ac questo mese", tone: "on" as const, href: true };
    const html = renderToStaticMarkup(<AiStatusChipView model={m} onOpen={() => {}} compact />);
    expect(html).toContain("<button");
    expect(html).toContain('title="AI accesa \u00b7 1,20 \u20ac questo mese"');
    expect(html).toContain("Apri Chiavi dei modelli AI");
    expect(html).toMatch(/class="sr-only"> \(AI accesa \u00b7 1,20 \u20ac questo mese\)</);
    expect(html).toMatch(/AI accesa<span class="sr-only"/);
  });
  it("compact member with a plain state: no extra title or screen-reader text", () => {
    const html = renderToStaticMarkup(<AiStatusChipView model={{ label: "AI spenta", tone: "off", href: false }} onOpen={() => {}} compact />);
    expect(html).toContain("AI spenta");
    expect(html).not.toContain("sr-only");
    expect(html).not.toContain("title=");
  });
});

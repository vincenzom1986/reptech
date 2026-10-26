import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AccountBlockView } from "./Sidebar";

const me = { user: { name: "Anna", email: "a@x.it" }, org: { name: "Acme" } };
const html = (showAi: boolean, who: typeof me | null = me) =>
  renderToStaticMarkup(<AccountBlockView showAi={showAi} me={who} onOpenAi={() => {}} onHelp={() => {}} logout={() => {}} />);

describe("AccountBlockView", () => {
  it("always has Aiuto and Esci (listening and reptech)", () => {
    for (const showAi of [true, false]) {
      const h = html(showAi);
      expect(h).toContain(">Aiuto<");
      expect(h).toContain(">Esci<");
      expect(h).toContain("Anna");
      expect(h).toContain("Acme");
    }
  });
  it("shows the AI chip slot only when showAi is true (listening project)", () => {
    // AiStatusChip renders nothing while the status is unknown, so check the wrapper by its padding class
    expect(html(true)).toContain("px-3 pb-1");
    expect(html(false)).not.toContain("px-3 pb-1");
  });
  it("organization name is readable on the dark sidebar (text-white/60 or lighter)", () => {
    expect(html(false)).toMatch(/text-white\/60">Acme</);
  });
});

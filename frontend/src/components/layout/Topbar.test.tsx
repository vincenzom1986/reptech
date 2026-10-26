import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { Topbar } from "./Topbar";

describe("Topbar", () => {
  it("title and one-line subtitle (truncate), no action wrapper without children", () => {
    const html = renderToStaticMarkup(<Topbar title="Sintesi" subtitle="Il quadro del periodo" />);
    expect(html).toContain("<h1");
    expect(html).toMatch(/<p class="truncate[^"]*"/);
    expect(html).not.toContain("shrink-0 items-center gap-2");
  });
  it("shows the single action when given", () => {
    expect(renderToStaticMarkup(<Topbar title="Sintesi"><button>Report completo →</button></Topbar>)).toContain("Report completo →");
  });
  it("every page subtitle in App.tsx is at most 60 characters", () => {
    const src = readFileSync(new URL("../../App.tsx", import.meta.url), "utf8");
    const block = src.slice(src.indexOf("const SUBTITLES"), src.indexOf("const TITLES"));
    const texts = [...block.matchAll(/:\s*"([^"\n]+)"/g)].map((m) => m[1]);
    expect(texts.length).toBeGreaterThan(10);
    expect(texts.filter((t) => t.length > 60)).toEqual([]);
  });
});

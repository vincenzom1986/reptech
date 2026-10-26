import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TabPanel, Tabs, nextTabIndex, panelId, tabId } from "./Tabs";

describe("nextTabIndex", () => {
  it("Right/Left move by one and wrap around", () => {
    expect(nextTabIndex(0, "ArrowRight", 4)).toBe(1);
    expect(nextTabIndex(3, "ArrowRight", 4)).toBe(0);
    expect(nextTabIndex(0, "ArrowLeft", 4)).toBe(3);
    expect(nextTabIndex(2, "ArrowLeft", 4)).toBe(1);
  });
  it("Home/End go to the ends; other keys do nothing", () => {
    expect(nextTabIndex(2, "Home", 4)).toBe(0);
    expect(nextTabIndex(0, "End", 4)).toBe(3);
    expect(nextTabIndex(1, "Enter", 4)).toBeNull();
    expect(nextTabIndex(0, "ArrowRight", 0)).toBeNull();
  });
});

describe("Tabs", () => {
  const tabs = [{ id: "a", label: "Uno" }, { id: "b", label: "Due" }, { id: "c", label: "Tre" }] as const;
  const h = renderToStaticMarkup(
    <>
      <Tabs label="Schede" idBase="x" tabs={tabs} selected="b" onSelect={() => {}} />
      <TabPanel idBase="x" id="b"><p>contenuto</p></TabPanel>
    </>,
  );
  it("a named tablist with one tab per entry, only the selected one is aria-selected and focusable", () => {
    expect(h).toContain('role="tablist" aria-label="Schede"');
    expect((h.match(/role="tab"/g) ?? []).length).toBe(3);
    expect((h.match(/aria-selected="true"/g) ?? []).length).toBe(1);
    expect(h).toMatch(/aria-selected="true"[^>]*tabindex="0"[^>]*>Due</);
    expect((h.match(/tabindex="-1"/g) ?? []).length).toBe(2);
  });
  it("the selected tab and its panel point at each other", () => {
    expect(h).toContain(`id="${tabId("x", "b")}" aria-selected="true" aria-controls="${panelId("x", "b")}"`);
    expect(h).toContain(`role="tabpanel" id="${panelId("x", "b")}" aria-labelledby="${tabId("x", "b")}"`);
    // unselected tabs reference no panel (their panels are not rendered)
    expect((h.match(/aria-controls=/g) ?? []).length).toBe(1);
  });
  it("tabs are real buttons, none nested", () => {
    expect((h.match(/<button/g) ?? []).length).toBe(3);
    expect(h).not.toMatch(/<button[^>]*>[^<]*<button/);
  });
});

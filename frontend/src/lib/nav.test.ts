import { describe, expect, it } from "vitest";
import { FIRST_TABS, navGroups, resolveSection, withTab } from "./nav";

const ids = (g: { items: { id: string }[] }) => g.items.map((i) => i.id);

describe("navGroups", () => {
  it("listening: four pages in Social web listening, the full report in a group of its own", () => {
    const g = navGroups("listening", false);
    expect(g.map((x) => x.id)).toEqual(["listening", "web", "report", "tools"]);
    expect(ids(g[0])).toEqual(["sintesi", "sentiment", "conversazioni", "temi"]);
    expect(g[0].items.map((i) => i.label)).toEqual(["Sintesi", "Sentiment", "Conversazioni", "Temi e brand"]);
    expect(ids(g[1])).toEqual(["traffico", "impatto"]);
    expect(ids(g[2])).toEqual(["report"]);
    expect(g[2].numbered).toBe(false);
    expect(ids(g[3])).toEqual(["dati", "collegamenti"]);
  });
  it("Community and Trend are no longer menu entries (they are tabs)", () => {
    const all = navGroups("listening", true).flatMap(ids);
    expect(all).not.toContain("community");
    expect(all).not.toContain("trend");
  });
  it("one Sentiment entry replaces Positivo, Neutro and Negativo", () => {
    const item = navGroups("listening", false)[0].items.find((i) => i.id === "sentiment");
    expect(item?.label).toBe("Sentiment");
  });
  it("reptech menu unchanged, supervisor adds three", () => {
    const base = ["rt-home", "rt-social", "rt-news", "rt-comp", "rt-enti", "rt-annual", "rt-report", "dati"];
    const g = navGroups("reptech", false);
    expect(g).toHaveLength(1);
    expect(ids(g[0])).toEqual(base);
    expect(ids(navGroups("reptech", true)[0])).toEqual([...base, "rt-monitor", "rt-inter", "rt-config"]);
  });
});

describe("resolveSection", () => {
  it("the old sentiment pages open Sentiment on the matching tab", () => {
    expect(resolveSection("positivo")).toEqual({ section: "sentiment", tab: "positive" });
    expect(resolveSection("neutro")).toEqual({ section: "sentiment", tab: "neutral" });
    expect(resolveSection("negativo")).toEqual({ section: "sentiment", tab: "negative" });
  });
  it("the menu entry Sentiment always opens on Negativo (no memory of the last tab)", () => {
    expect(resolveSection("sentiment")).toEqual({ section: "sentiment", tab: "negative" });
  });
  it("the old Community and Trend pages open the matching tab", () => {
    expect(resolveSection("community")).toEqual({ section: "conversazioni", tab: "promoter" });
    expect(resolveSection("trend")).toEqual({ section: "temi", tab: "tempo" });
  });
  it("the menu entries Conversazioni and Temi e brand always open their first tab", () => {
    expect(resolveSection("conversazioni")).toEqual({ section: "conversazioni", tab: "rilevanti" });
    expect(resolveSection("temi")).toEqual({ section: "temi", tab: "temi" });
  });
  it("every other id is unchanged and carries no tab", () => {
    for (const id of ["sintesi", "dati", "report", "impatto", "traffico", "rt-home", "settings"] as const) {
      expect(resolveSection(id)).toEqual({ section: id });
    }
  });
});

describe("withTab", () => {
  it("sets the tab of the page opened, keeps the others", () => {
    const t = withTab({ ...FIRST_TABS, sentiment: "positive" }, resolveSection("community"));
    expect(t).toEqual({ sentiment: "positive", conversazioni: "promoter", temi: "temi" });
  });
  it("a page without tabs changes nothing", () => {
    const t = { ...FIRST_TABS, temi: "tempo" as const };
    expect(withTab(t, resolveSection("report"))).toBe(t);
  });
});

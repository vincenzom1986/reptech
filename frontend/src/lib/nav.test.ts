import { describe, expect, it } from "vitest";
import { navGroups } from "./nav";

const ids = (g: { items: { id: string }[] }) => g.items.map((i) => i.id);

describe("navGroups", () => {
  it("listening: Temi inside Social web listening, the full report in a group of its own", () => {
    const g = navGroups("listening", false);
    expect(g.map((x) => x.id)).toEqual(["listening", "web", "report", "tools"]);
    expect(ids(g[0])).toEqual(["sintesi", "positivo", "neutro", "negativo", "conversazioni", "community", "trend", "temi"]);
    expect(ids(g[1])).toEqual(["traffico", "impatto"]);
    expect(ids(g[2])).toEqual(["report"]);
    expect(g[2].numbered).toBe(false);
    expect(ids(g[3])).toEqual(["dati", "collegamenti"]);
  });
  it("the trend section is labelled Trend e brand", () => {
    const item = navGroups("listening", false)[0].items.find((i) => i.id === "trend");
    expect(item?.label).toBe("Trend e brand");
  });
  it("reptech menu unchanged, supervisor adds three", () => {
    const base = ["rt-home", "rt-social", "rt-news", "rt-comp", "rt-enti", "rt-annual", "rt-report", "dati"];
    const g = navGroups("reptech", false);
    expect(g).toHaveLength(1);
    expect(ids(g[0])).toEqual(base);
    expect(ids(navGroups("reptech", true)[0])).toEqual([...base, "rt-monitor", "rt-inter", "rt-config"]);
  });
});

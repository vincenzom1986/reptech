import { describe, expect, it } from "vitest";
import { group, net, netN, pct, ranked, sc, sumInteractions, sumReach } from "./core";
import { row } from "./fixtures";

describe("core", () => {
  it("sc ignores null sentiment", () => {
    const c = sc([row({ s: "positive" }), row({ s: null }), row({ s: "negative" }), row({ s: "negative" })]);
    expect(c).toEqual({ positive: 1, neutral: 0, negative: 2 });
  });
  it("netN / net round and handle empty", () => {
    expect(netN(0, 0)).toBeNull();
    expect(net(0, 0)).toBe("–");
    expect(netN(2, 1)).toBe(33);
    expect(net(2, 1)).toBe("+33%");
    expect(net(1, 2)).toBe("-33%");
    expect(net(1, 1)).toBe("0%");
    expect(net(3, 0)).toBe("+100%");
  });
  it("pct rounds and handles zero denominator", () => {
    expect(pct(1, 3)).toBe("33%");
    expect(pct(2, 3)).toBe("67%");
    expect(pct(1, 0)).toBe("–");
  });
  it("group puts multi-theme rows in every group and skips empties", () => {
    const rows = [row({ t: ["A", "B"] }), row({ t: ["A"] }), row({ t: [] }), row({ t: ["B", "B"] })];
    const g = group(rows, "t");
    expect(g.get("A")!.length).toBe(2);
    expect(g.get("B")!.length).toBe(2);
    expect(g.size).toBe(2);
    expect(group([row({ a: "" }), row({ a: "x" })], "a").size).toBe(1);
  });
  it("ranked sorts by size then key, honours skip", () => {
    const rows = [row({ p: "b" }), row({ p: "a" }), row({ p: "c" }), row({ p: "c" })];
    expect(ranked(rows, "p").map((x) => x[0])).toEqual(["c", "a", "b"]);
    expect(ranked(rows, "p", ["c"]).map((x) => x[0])).toEqual(["a", "b"]);
    expect(ranked(rows, (r) => r.p.toUpperCase())[0][0]).toBe("C");
  });
  it("sums", () => {
    const rows = [row({ r: 10, i: 2 }), row({ r: 5, i: 1 })];
    expect(sumReach(rows)).toBe(15);
    expect(sumInteractions(rows)).toBe(3);
  });
});

import { describe, expect, it } from "vitest";
import { deltaBadge } from "./delta";

describe("deltaBadge", () => {
  it("null without previous", () => {
    expect(deltaBadge(5, null)).toBeNull();
    expect(deltaBadge(null, 3)).toBeNull();
  });
  it("flat when equal", () => expect(deltaBadge(4, 4)).toEqual({ text: "= ", tone: "flat" }));
  it("up in points", () => expect(deltaBadge(10, 7)).toEqual({ text: "▲ 3 pt", tone: "up" }));
  it("down is bad unless inverted", () => {
    expect(deltaBadge(5, 8)).toEqual({ text: "▼ 3 pt", tone: "down" });
    expect(deltaBadge(5, 8, "%", true)).toEqual({ text: "▼ 3 pt", tone: "up" });
  });
  it("counts use grouped numbers", () => expect(deltaBadge(2500, 1000, "n")?.text).toBe("▲ 1.500"));
});

import { neutralTone } from "./delta";
describe("neutralTone", () => {
  it("keeps the text, makes the tone grey; null stays null", () => {
    expect(neutralTone(deltaBadge(5, 8, "n"))).toEqual({ text: "▼ 3", tone: "flat" });
    expect(neutralTone(null)).toBeNull();
  });
});

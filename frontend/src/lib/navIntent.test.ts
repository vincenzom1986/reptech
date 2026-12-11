import { describe, expect, it } from "vitest";
import { setNavIntent, takeNavIntent } from "./navIntent";

describe("navIntent", () => {
  it("la scheda richiesta si legge una sola volta e solo dalla sezione giusta", () => {
    setNavIntent("settings", "ai");
    expect(takeNavIntent("rt-rdi")).toBeUndefined();
    expect(takeNavIntent("settings")).toBe("ai");
    expect(takeNavIntent("settings")).toBeUndefined();
  });
});

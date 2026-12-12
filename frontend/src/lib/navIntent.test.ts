import { describe, expect, it } from "vitest";
import { peekNavIntent, setNavIntent, takeNavIntent } from "./navIntent";

describe("navIntent", () => {
  it("la scheda richiesta si legge una sola volta e solo dalla sezione giusta", () => {
    setNavIntent("settings", "ai");
    expect(takeNavIntent("rt-rdi")).toBeUndefined();
    expect(takeNavIntent("settings")).toBe("ai");
    expect(takeNavIntent("settings")).toBeUndefined();
  });
  it("peek legge senza consumare (StrictMode ripete l'inizializzatore di useState); take consuma", () => {
    setNavIntent("rt-rdi", "new");
    expect(peekNavIntent("rt-rdi")).toBe("new");
    expect(peekNavIntent("rt-rdi")).toBe("new");
    expect(peekNavIntent("ai")).toBeUndefined();
    expect(takeNavIntent("rt-rdi")).toBe("new");
    expect(peekNavIntent("rt-rdi")).toBeUndefined();
  });
});

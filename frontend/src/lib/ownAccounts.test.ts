import { describe, expect, it } from "vitest";
import type { IndexConfigData } from "@/api";
import { MAX_OWN_ACCOUNTS, addAccount, buildOwnSavePayload, normalizeAccount, removeAccount, suggestAccounts } from "./ownAccounts";

describe("ownAccounts", () => {
  it("normalizes like the server: no @, lower case, spaces trimmed and collapsed", () => {
    expect(normalizeAccount(" @VeraLab ")).toBe("veralab");
    expect(normalizeAccount("@@L'Estetista   Cinica")).toBe("l'estetista cinica");
  });
  it("adds a normalized account and refuses empty, duplicate (any case), too long and over the limit", () => {
    expect(addAccount([], "@VeraLab")).toEqual({ list: ["veralab"], error: null });
    expect(addAccount(["veralab"], " VERALAB ").error).toBe("@veralab è già nell'elenco");
    expect(addAccount([], "  @ ").error).toBe("Scrivi il nome dell'account");
    expect(addAccount([], "x".repeat(61)).error).toContain("60");
    const full = Array.from({ length: MAX_OWN_ACCOUNTS }, (_, i) => `a${i}`);
    const r = addAccount(full, "nuovo");
    expect(r.error).toBe("Massimo 20 account");
    expect(r.list).toBe(full);
  });
  it("removes an account", () => {
    expect(removeAccount(["veralab", "overskin"], "veralab")).toEqual(["overskin"]);
  });
  it("suggests the top owners by mentions, without those already in the list (max 8)", () => {
    const owners = [{ k: "b", n: "B", c: 5 }, { k: "veralab", n: "VeraLab", c: 90 }, { k: "a", n: "A", c: 5 }, ...Array.from({ length: 10 }, (_, i) => ({ k: `z${i}`, n: `z${i}`, c: 1 }))];
    const s = suggestAccounts(owners, ["veralab"]);
    expect(s.map((o) => o.k).slice(0, 2)).toEqual(["a", "b"]);
    expect(s).toHaveLength(8);
    expect(s.some((o) => o.k === "veralab")).toBe(false);
  });
  it("save payload keeps every other key and does not mutate the config", () => {
    const cfg = { use_engagement_fallback: true, tracked_brands: [{ name: "X", keywords: ["x"] }], own_accounts: ["old"] } as unknown as IndexConfigData;
    const out = buildOwnSavePayload(cfg, ["veralab"]);
    expect(out).toEqual({ use_engagement_fallback: true, tracked_brands: [{ name: "X", keywords: ["x"] }], own_accounts: ["veralab"] });
    expect(cfg.own_accounts).toEqual(["old"]);
  });
});

import { withPending } from "./ownAccounts";

describe("withPending (text typed but not added)", () => {
  it("adds the pending text to the list to save", () => {
    expect(withPending(["veralab"], " @Overskin ")).toEqual({ list: ["veralab", "overskin"], error: null });
  });
  it("empty or already listed text changes nothing", () => {
    expect(withPending(["veralab"], "  ")).toEqual({ list: ["veralab"], error: null });
    expect(withPending(["veralab"], "@VERALAB")).toEqual({ list: ["veralab"], error: null });
  });
  it("an invalid text blocks the save with a clear message", () => {
    const full = Array.from({ length: 20 }, (_, i) => `a${i}`);
    expect(withPending(full, "nuovo")).toEqual({ list: full, error: "Account non aggiunto: Massimo 20 account" });
    expect(withPending([], "x".repeat(61)).error).toContain("Account non aggiunto: Nome troppo lungo");
  });
});

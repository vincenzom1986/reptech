import { describe, expect, it } from "vitest";
import type { LlmKeyStatus } from "@/api";
import { authLine, countKeys, countsText, keyHealth, keyWarnings, lastCheck, requestLine } from "./keyStatus";

const key = (over: Partial<LlmKeyStatus> = {}): LlmKeyStatus => ({
  provider: "openrouter", label: "OpenRouter", configured: true, source: "db", hint: "…a1b2", updated_at: null,
  format_ok: true, same_as: [], auth: null, request: null, ...over,
});
const ok = (at: string, credit_usd: number | null = null) => ({ ok: true, code: "ok", message: "Chiave valida.", at, credit_usd });
const fail = (code: string, at: string, message = "Chiave rifiutata: controlla di averla copiata per intero.") => ({ ok: false, code, message, at });

describe("keyHealth", () => {
  it("none / unverified / ok / problem", () => {
    expect(keyHealth(key({ configured: false }))).toBe("none");
    expect(keyHealth(key())).toBe("unverified");
    expect(keyHealth(key({ auth: ok("2026-10-26T09:00:00") }))).toBe("ok");
    expect(keyHealth(key({ auth: fail("invalid", "2026-10-26T09:00:00") }))).toBe("problem");
    expect(keyHealth(key({ auth: fail("network", "2026-10-26T09:00:00") }))).toBe("unverified");
  });
  it("uses the latest of verification and request", () => {
    const k = key({ auth: ok("2026-10-26T09:00:00"), request: fail("credit", "2026-10-26T10:00:00") });
    expect(lastCheck(k)?.code).toBe("credit");
    expect(keyHealth(k)).toBe("problem");
    const fixed = key({ auth: ok("2026-10-26T11:00:00"), request: fail("credit", "2026-10-26T10:00:00") });
    expect(keyHealth(fixed)).toBe("ok");
    // a temporary failure after a good verification keeps the key valid
    expect(keyHealth(key({ auth: ok("2026-10-26T09:00:00"), request: fail("rate", "2026-10-26T10:00:00") }))).toBe("ok");
  });
  it("counts as text, not only colour", () => {
    const c = countKeys([key({ auth: ok("2026-10-26T09:00:00") }), key({ auth: ok("2026-10-26T09:00:00") }), key({ auth: fail("invalid", "x") }), key({ configured: false })]);
    expect(c).toEqual({ verified: 2, problem: 1, unverified: 0 });
    expect(countsText(c)).toBe("2 chiavi verificate · 1 con problemi");
    expect(countsText({ verified: 1, problem: 0, unverified: 1 })).toBe("1 chiave verificata · 1 da verificare");
  });
});

describe("lines and warnings", () => {
  it("auth line: valid with date and OpenRouter credit; error with the server message; never verified", () => {
    expect(authLine(key({ auth: ok("2026-10-26T09:12:04", 12.5) }), "UTC")).toEqual({ tone: "ok", text: "Valida · verificata il 26/10/2026 09:12 · credito residuo 12,50 USD" });
    expect(authLine(key({ auth: fail("invalid", "2026-10-26T09:12:04") }), "UTC")).toEqual({ tone: "error", text: "Chiave rifiutata: controlla di averla copiata per intero. (verifica del 26/10/2026 09:12)" });
    expect(authLine(key())?.text).toBe("Non ancora verificata: premi «Verifica».");
    expect(authLine(key({ configured: false }))).toBeNull();
  });
  it("request line is separate", () => {
    expect(requestLine(key({ request: ok("2026-10-26T09:13:00") }), "UTC")?.text).toBe("Richiesta di prova riuscita · 26/10/2026 09:13");
    expect(requestLine(key({ request: fail("credit", "2026-10-26T09:13:00", "Credito esaurito.") }), "UTC")).toEqual({ tone: "error", text: "Richiesta di prova non riuscita: Credito esaurito. (26/10/2026 09:13)" });
    expect(requestLine(key())).toBeNull();
  });
  it("format warning only while the key is not accepted; same key warning always", () => {
    expect(keyWarnings(key({ format_ok: false }))).toEqual(["Questa chiave non sembra di OpenRouter."]);
    expect(keyWarnings(key({ format_ok: false, auth: fail("invalid", "x") }))).toEqual(["Questa chiave non sembra di OpenRouter."]);
    expect(keyWarnings(key({ format_ok: false, auth: ok("x") }))).toEqual([]);
    expect(keyWarnings(key({ same_as: ["Google Gemini"], auth: ok("x") }))).toEqual(["La stessa chiave è salvata anche per Google Gemini: una delle due non può essere giusta."]);
    expect(keyWarnings(key({ configured: false, format_ok: false }))).toEqual([]);
  });
});

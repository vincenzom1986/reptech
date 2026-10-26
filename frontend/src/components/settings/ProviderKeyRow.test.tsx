import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { LlmKeyStatus } from "@/api";
import { ProviderKeyView } from "./ProviderKeyRow";

const noop = () => {};
const render = (status: LlmKeyStatus, extra: Partial<Parameters<typeof ProviderKeyView>[0]> = {}) =>
  renderToStaticMarkup(<ProviderKeyView status={status} value="" onValue={noop} busy={null} onSave={noop} onVerify={noop} onTest={noop} onRemove={noop} timeZone="UTC" {...extra} />);

const base: LlmKeyStatus = { provider: "anthropic", label: "Anthropic (Claude)", configured: true, source: "db", hint: "…Xy12", updated_at: null, format_ok: true, same_as: [], auth: null, request: null };
// real case seen live: the same value saved for Anthropic (refused) and Gemini (accepted)
const anthropic: LlmKeyStatus = {
  ...base, format_ok: false, same_as: ["Google Gemini"],
  auth: { ok: false, code: "invalid", message: "Chiave rifiutata: controlla di averla copiata per intero e che sia di Anthropic (Claude).", at: "2026-10-26T09:12:04" },
};
const gemini: LlmKeyStatus = {
  ...base, provider: "gemini", label: "Google Gemini", format_ok: true, same_as: ["Anthropic (Claude)"],
  auth: { ok: true, code: "ok", message: "Chiave valida.", at: "2026-10-26T09:12:05" },
};

describe("ProviderKeyView", () => {
  it("same key + a refused one: the refused card says why, the format and same-key warnings as text", () => {
    const html = render(anthropic);
    expect(html).toContain("Problema");
    expect(html).toMatch(/role="alert"[^>]*>Chiave rifiutata: controlla di averla copiata per intero e che sia di Anthropic \(Claude\)\. \(verifica del 26\/10\/2026 09:12\)/);
    expect(html).toContain("Attenzione: Questa chiave non sembra di Anthropic (Claude).");
    expect(html).toContain("La stessa chiave è salvata anche per Google Gemini: una delle due non può essere giusta.");
  });
  it("the accepted card is valid, keeps the same-key warning, drops the format one", () => {
    const html = render({ ...gemini, format_ok: false });
    expect(html).toContain("Valida · verificata il 26/10/2026 09:12");
    expect(html).not.toContain("non sembra di");
    expect(html).toContain("La stessa chiave è salvata anche per Anthropic (Claude)");
    expect(html).not.toContain('role="alert"');
  });
  it("never verified, saved in the app, separate request state, clear button names", () => {
    expect(render(base)).toContain("Da verificare");
    // a real request that worked proves the key works, even before «Verifica»
    const html = render({ ...base, request: { ok: true, code: "ok", message: "x", at: "2026-10-26T09:13:00" } });
    expect(html).toContain("Non ancora verificata");
    expect(html).toContain(">Valida<");
    expect(html).toContain("Chiave salvata nell&#x27;app (…Xy12)");
    expect(html).not.toContain("in-app");
    expect(html).toContain("Richiesta di prova riuscita · 26/10/2026 09:13");
    expect(html).toContain('aria-label="Verifica la chiave di Anthropic (Claude)"');
    expect(html).toContain('aria-label="Prova una richiesta con la chiave di Anthropic (Claude)"');
    expect(html).toContain("controlla la chiave senza spendere");
    expect(html).toContain("costa pochissimo");
  });
  it("no key: only the field and Salva", () => {
    const html = render({ ...base, configured: false, source: null, hint: null });
    expect(html).toContain("Nessuna chiave salvata");
    expect(html).not.toContain(">Verifica<");
    expect(html).not.toContain("Prova una richiesta");
    expect(html).not.toContain("Rimuovi");
  });
  it("an action error is an alert", () => {
    expect(render(base, { error: "Verifica non riuscita. Riprova." })).toMatch(/role="alert"[^>]*>Verifica non riuscita/);
  });
});

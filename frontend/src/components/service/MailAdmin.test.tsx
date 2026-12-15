import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

vi.mock("@/api", () => ({
  getMailSettings: vi.fn(),
  sendTestMail: vi.fn(),
  saveMailSettings: vi.fn(async (body: unknown) => ({ ...(body as object), password_set: true, source: "interfaccia", env_configured: false })),
}));

import { saveMailSettings, type MailSettings } from "@/api";
import { DEFAULT_FROM_NAME, EMPTY_FORM, MailFormView, gmailPreset, isDirty, submitMail, toPayload } from "./MailAdmin";

const settings: MailSettings = {
  enabled: true, host: "smtp.gmail.com", port: 587, security: "starttls", username: "a@gmail.com",
  from_address: "a@gmail.com", from_name: "EY RepTech", password_set: true, source: "interfaccia", env_configured: false,
};
const noop = () => {};
const view = (over: Partial<Parameters<typeof MailFormView>[0]> = {}) => renderToStaticMarkup(
  <MailFormView form={{ ...settings }} settings={settings} password="" clearPassword={false} testTo="" saveMsg={null} testMsg={null}
    onChange={noop} onPassword={noop} onClearPassword={noop} onGmail={noop} onSave={noop} onTestTo={noop} onTest={noop} {...over} />);

describe("Posta in uscita", () => {
  it("mostra i campi, il preset Gmail, l'aiuto e la password solo come «impostata»", () => {
    const html = view();
    for (const t of ["Server SMTP", "Porta", "Sicurezza della connessione", "Utente", "Mittente (From)", "Nome del mittente",
      "Usa Gmail", "Salva", "Invia e-mail di prova", "myaccount.google.com/apppasswords", "password per le app", "Impostata"])
      expect(html).toContain(t);
    expect(html).toContain('type="password"');
    expect(html).toContain('value=""');                 // il campo password non è mai precompilato
    expect(html).toContain("Cancella la password salvata");
  });

  it("senza password salvata non offre la cancellazione", () => {
    expect(view({ settings: { ...settings, password_set: false } })).not.toContain("Cancella la password salvata");
  });

  it("«Usa Gmail» precompila server, porta, STARTTLS e mittente = utente, senza toccare il nome del mittente", () => {
    const f = gmailPreset({ ...EMPTY_FORM, username: "reptech@gmail.com", from_name: "Banca", port: 25, security: "none" });
    expect(f).toMatchObject({ enabled: true, host: "smtp.gmail.com", port: 587, security: "starttls",
      from_address: "reptech@gmail.com", from_name: "Banca" });
  });

  it("il salvataggio non manda la password vuota, la manda se scritta, e la cancella solo su richiesta", async () => {
    expect(toPayload(EMPTY_FORM, "", false)).not.toHaveProperty("password");
    expect(toPayload(EMPTY_FORM, "abcd", false).password).toBe("abcd");
    const cleared = toPayload(EMPTY_FORM, "abcd", true);
    expect(cleared.clear_password).toBe(true);
    expect(cleared).not.toHaveProperty("password");
    expect(toPayload({ ...EMPTY_FORM, from_name: "  " }, "", false).from_name).toBe(DEFAULT_FROM_NAME);

    const out = await submitMail({ ...EMPTY_FORM, host: "smtp.gmail.com", enabled: true }, "segreta", false);
    expect(saveMailSettings).toHaveBeenCalledWith(expect.objectContaining({ host: "smtp.gmail.com", password: "segreta" }));
    expect(out.password_set).toBe(true);
  });

  it("se la configurazione non è attiva lo dice, e dice quale server si userebbe", () => {
    const off = view({ settings: { ...settings, enabled: false, source: "ambiente", env_configured: true } });
    expect(off).toContain("non è attiva");
    expect(off).toContain("variabili d&#x27;ambiente");
    expect(view({ settings: { ...settings, enabled: false, source: "nessuna" } })).toContain("le e-mail non partono");
    expect(view()).not.toContain("non è attiva");
  });

  it("riconosce le modifiche non salvate, che la prova salva prima di inviare", () => {
    const f = { ...settings } as never;
    expect(isDirty(f, settings, "", false)).toBe(false);
    expect(isDirty({ ...settings, enabled: false } as never, settings, "", false)).toBe(true);
    expect(isDirty(f, settings, "nuova", false)).toBe(true);
    expect(isDirty(f, settings, "", true)).toBe(true);
  });
});

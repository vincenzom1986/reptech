import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { OwnAccountsView, type OwnAccountsViewProps } from "./OwnAccountsManager";

const noop = () => {};
const view = (over: Partial<OwnAccountsViewProps> = {}) =>
  renderToStaticMarkup(<OwnAccountsView list={["veralab"]} draft="" onDraft={noop} onAdd={noop} onRemove={noop}
    suggestions={[{ k: "overskin", n: "Overskin", c: 2003 }]} error={null} saved={false} saving={false} onSave={noop} {...over} />);

describe("OwnAccountsView", () => {
  it("lists the accounts with a remove button each and an add field", () => {
    const h = view();
    expect(h).toContain("@veralab");
    expect(h).toContain('aria-label="Rimuovi @veralab"');
    expect(h).toContain('aria-label="Nome dell&#x27;account"');
    expect(h).toContain(">Aggiungi<");
  });
  it("suggests accounts from the data as buttons with the mention count", () => {
    const h = view();
    expect(h).toContain("Suggeriti dai tuoi dati");
    expect(h).toContain('aria-label="Aggiungi @Overskin (2.003 mention)"');
  });
  it("empty list, no suggestions, error and saved messages", () => {
    const h = view({ list: [], suggestions: [], error: "Massimo 20 account", saved: true });
    expect(h).toContain("Nessun account nell&#x27;elenco.");
    expect(h).toContain("Nessun altro account dei post nei dati.");
    expect(h).toMatch(/role="alert"[^>]*>Massimo 20 account/);
    expect(h).toContain("Salvato.");
  });
  it("disables adding at the limit of 20", () => {
    const h = view({ list: Array.from({ length: 20 }, (_, i) => `a${i}`) });
    expect(h).toMatch(/type="submit"[^>]*disabled=""/);
  });
});

import { NO_OWNERS_TEXT } from "./OwnAccountsManager";

describe("OwnAccountsView · no owners in the data", () => {
  it("says to add the accounts by hand", () => {
    const h = view({ suggestions: [], noOwners: true });
    expect(h).toContain(NO_OWNERS_TEXT);
    expect(h).not.toContain("Nessun altro account");
  });
});

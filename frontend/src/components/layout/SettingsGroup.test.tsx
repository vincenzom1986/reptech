import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { SettingsGroup } from "./Sidebar";

const noop = () => {};

describe("menu Impostazioni", () => {
  it("è aperto quando una sua voce è attiva e mostra Modelli AI solo agli amministratori", () => {
    const admin = renderToStaticMarkup(<SettingsGroup section="ai" onSection={noop} supervisor />);
    expect(admin).toContain("Impostazioni");
    expect(admin).toContain('aria-expanded="true"');
    expect(admin).toContain("Organizzazione");
    expect(admin).toContain("Modelli AI");
    expect(admin).toContain('aria-current="page"');
    const member = renderToStaticMarkup(<SettingsGroup section="settings" onSection={noop} supervisor={false} />);
    expect(member).toContain("Organizzazione");
    expect(member).not.toContain("Modelli AI");
  });

  it("è chiuso in un'altra sezione", () => {
    const html = renderToStaticMarkup(<SettingsGroup section="dati" onSection={noop} supervisor />);
    expect(html).toContain('aria-expanded="false"');
    expect(html).not.toContain("Organizzazione");
  });
});

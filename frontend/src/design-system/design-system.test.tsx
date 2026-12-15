import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ConfirmDialog, Drawer, EmptyState, ErrorBlock, FormField, PageHeader, StatusBadge, TextInput, UnderlineTabPanel, UnderlineTabs, typography } from "@/design-system";

const noop = () => {};

describe("token", () => {
  it("sei livelli tipografici", () => {
    expect(Object.keys(typography)).toEqual(["heading", "subheading", "body", "muted", "caption", "label"]);
  });
});

describe("StatusBadge", () => {
  it("variante semantica, testo e pallino facoltativo", () => {
    const ok = renderToStaticMarkup(<StatusBadge variant="success" dot>Online</StatusBadge>);
    expect(ok).toContain('data-status="success"');
    expect(ok).toContain("text-pos");
    expect(ok).toContain("Online");
    expect(ok).toContain('aria-hidden="true"');
    const warn = renderToStaticMarkup(<StatusBadge variant="warning">Global</StatusBadge>);
    expect(warn).toContain("text-warn");
    expect(warn).not.toContain('aria-hidden="true"');
  });
});

describe("UnderlineTabs", () => {
  const tabs = [{ key: "a", label: "Prima" }, { key: "b", label: "Seconda" }] as const;
  it("tablist con la scheda attiva viola e collegata al pannello", () => {
    const html = renderToStaticMarkup(<>
      <UnderlineTabs idPrefix="t" ariaLabel="Sezioni" tabs={tabs} value="b" onChange={noop} />
      <UnderlineTabPanel idPrefix="t" value="b">contenuto</UnderlineTabPanel>
    </>);
    expect(html).toContain('role="tablist"');
    expect(html).toContain('aria-label="Sezioni"');
    expect(html.match(/role="tab"/g)).toHaveLength(2);
    expect(html).toMatch(/id="t-tab-b"[^>]*aria-selected="true"[^>]*aria-controls="t-panel-b"[^>]*tabindex="0"[^>]*class="[^"]*border-primary text-primary/);
    expect(html).toMatch(/id="t-tab-a"[^>]*aria-selected="false"[^>]*tabindex="-1"/);
    expect(html).toContain('role="tabpanel" id="t-panel-b" aria-labelledby="t-tab-b"');
  });
});

describe("PageHeader", () => {
  it("titolo, sottotitolo, azioni; con band la fascia bianca con bordo inferiore", () => {
    const html = renderToStaticMarkup(<PageHeader band title="Impostazioni" subtitle="Sotto" actions={<button>Azione</button>}>schede</PageHeader>);
    expect(html).toMatch(/<h1[^>]*>Impostazioni<\/h1>/);
    expect(html).toContain("Sotto");
    expect(html).toContain("<button>Azione</button>");
    expect(html).toContain("border-b border-border bg-card");
    expect(html).toContain("schede");
    expect(renderToStaticMarkup(<PageHeader level={2} title="Area" />)).toMatch(/<h2[^>]*>Area<\/h2>/);
  });
});

describe("FormField", () => {
  it("collega etichetta, aiuto ed errore al controllo", () => {
    const html = renderToStaticMarkup(<FormField id="f1" label="Nome" required helper="aiuto" error="obbligatorio"><TextInput /></FormField>);
    expect(html).toContain('for="f1"');
    expect(html).toMatch(/<input[^>]*id="f1"[^>]*aria-describedby="f1-error f1-helper"[^>]*aria-invalid="true"/);
    expect(html).toContain('role="alert"');
    const ok = renderToStaticMarkup(<FormField id="f2" label="X" helper="aiuto"><TextInput /></FormField>);
    expect(ok).not.toContain("aria-invalid");
  });
});

describe("Drawer e ConfirmDialog", () => {
  it("chiusi non rendono nulla; aperti sono dialoghi modali con titolo", () => {
    expect(renderToStaticMarkup(<Drawer open={false} onClose={noop} title="T">x</Drawer>)).toBe("");
    const d = renderToStaticMarkup(<Drawer open onClose={noop} title="Aggiungi" footer={<button>Salva</button>}>corpo</Drawer>);
    expect(d).toContain('role="dialog"');
    expect(d).toContain('aria-modal="true"');
    expect(d).toMatch(/aria-labelledby="([^"]+)"[\s\S]*id="\1"[^>]*>Aggiungi/);
    expect(d).toContain('aria-label="Chiudi"');
    const c = renderToStaticMarkup(<ConfirmDialog open title="Sicuro?" confirmLabel="Elimina" danger onConfirm={noop} onCancel={noop}>testo</ConfirmDialog>);
    expect(c).toContain('role="alertdialog"');
    expect(c).toContain("Annulla");
    expect(c).toContain("Elimina");
  });
});

describe("EmptyState / ErrorBlock", () => {
  it("errore con Riprova", () => {
    expect(renderToStaticMarkup(<EmptyState title="Nessun elemento" />)).toContain("Nessun elemento");
    const e = renderToStaticMarkup(<ErrorBlock message="rete giù" onRetry={noop} />);
    expect(e).toContain('role="alert"');
    expect(e).toContain("rete giù");
    expect(e).toContain("Riprova");
    expect(renderToStaticMarkup(<ErrorBlock message="x" />)).not.toContain("Riprova");
  });
});

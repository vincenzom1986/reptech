import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { DeleteConfirmDialog, RetentionForm } from "./RetentionPanel";
import { parseMonths } from "@/lib/retention";

// Niente jsdom nel progetto: si verifica il markup (etichette, messaggi, stati ARIA) con il render server.
const policy = { updated_by: "Anna", updated_at: "2026-09-01T10:00:00", last_run_at: null, last_run_result: null,
  social_months: 12, news_months: null };
const noop = () => {};

function form(social: string, news: string, preview: Parameters<typeof RetentionForm>[0]["preview"] = null) {
  return renderToStaticMarkup(
    <RetentionForm draft={{ social_months: social, news_months: news }}
      errors={{ social_months: parseMonths("social_months", social).error, news_months: parseMonths("news_months", news).error }}
      onChange={noop} onSubmit={noop} saving={false} editable preview={preview} msg={null} policy={policy} />,
  );
}

describe("RetentionForm", () => {
  it("mostra i due campi etichettati e il termine in vigore", () => {
    const html = form("12", "");
    expect(html).toContain('<label for="ret-social_months"');
    expect(html).toContain("Contenuti social e interazioni digitali – mesi");
    expect(html).toContain("Articoli di stampa – mesi");
    expect(html).toContain('placeholder="per tutta la durata del contratto"');
    expect(html).toContain("In vigore: 12 mesi");
    expect(html).toContain("In vigore: per tutta la durata del contratto");
    expect(html).not.toContain('role="alert"');
    expect(html).toContain(">Salva<");
  });
  it("valore non valido: messaggio annunciato e campo marcato", () => {
    const html = form("0", "abc");
    expect(html.match(/role="alert"/g)?.length).toBe(2);
    expect(html).toContain('id="ret-social_months-err"');
    expect(html).toContain('aria-invalid="true"');
    expect(html).toContain("aria-describedby=\"ret-social_months-hint ret-social_months-err\"");
    expect(html).toContain("inserire un numero intero tra 1 e 120");
  });
  it("anteprima di quanto verrebbe cancellato", () => {
    const preview = { social: { months: 12, cutoff: "2025-09-30T00:00:00", count: 40 },
      news: { months: null, cutoff: null, count: 0 }, total: 40 };
    expect(form("12", "", preview)).toContain("40 contenuti (40 social, 0 articoli)");
    const none = { ...preview, social: { ...preview.social, count: 0 }, total: 0 };
    expect(form("12", "", none)).toContain("non verrebbe cancellato nessun contenuto");
  });
  it("sola lettura senza pulsante Salva", () => {
    const html = renderToStaticMarkup(
      <RetentionForm draft={{ social_months: "12", news_months: "" }} errors={{ social_months: null, news_months: null }}
        onChange={noop} onSubmit={noop} saving={false} editable={false} preview={null} msg={null} policy={policy} />);
    expect(html).not.toContain(">Salva<");
    expect(html).toContain("disabled");
  });
});

describe("DeleteConfirmDialog", () => {
  const counts = { social: 7, news: 3, total: 10 };
  it("dichiara il numero e l'irreversibilità, con dialog accessibile", () => {
    const html = renderToStaticMarkup(
      <DeleteConfirmDialog counts={counts} description="tutti i contenuti, di qualsiasi data" busy={false}
        onConfirm={noop} onCancel={noop} />);
    expect(html).toContain('role="alertdialog"');
    expect(html).toContain('aria-modal="true"');
    expect(html).toContain('aria-labelledby="del-title"');
    expect(html).toContain("Cancellare 10 contenuti?");
    expect(html).toContain("10 contenuti (7 social, 3 articoli)");
    expect(html).toContain("irreversibile");
    expect(html).toContain("Annulla");
    expect(html).toContain("Cancella definitivamente 10");
  });
  it("durante la cancellazione i pulsanti sono disattivati", () => {
    const html = renderToStaticMarkup(
      <DeleteConfirmDialog counts={counts} description="x" busy onConfirm={noop} onCancel={noop} />);
    expect(html).toContain("Cancellazione…");
    expect(html.match(/disabled=""/g)?.length).toBe(2);
  });
});

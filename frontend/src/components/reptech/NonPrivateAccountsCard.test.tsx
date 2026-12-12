import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { NonPrivateAccounts, NonPrivateImport } from "@/api";
import { EMPTY_ACCOUNT_DRAFT, NonPrivateAccountsView, NonPrivateDraft, accountDraftError, importSummary } from "./NonPrivateAccountsCard";

// Niente jsdom nel progetto: si verifica il markup (etichette, messaggi, stati ARIA) con il render server.
const CATEGORIES: NonPrivateAccounts["categories"] = [
  { id: "testata", label: "Testata o giornalista" }, { id: "azienda", label: "Azienda" },
  { id: "istituzione", label: "Istituzione" }, { id: "associazione", label: "Associazione" }, { id: "altro", label: "Altro" }];
const base: NonPrivateAccounts = { items: [
  { id: 1, channel: "Twitter", handle: "@Corriere", category: "testata", category_label: "Testata o giornalista",
    note: "quotidiano nazionale", created_by: "Anna", created_at: "2026-12-12T10:00:00" },
  { id: 2, channel: "Facebook", handle: "comune", category: "istituzione", category_label: "Istituzione",
    note: null, created_by: null, created_at: null },
], categories: CATEGORIES, editable: true, pending_recalc: false, pending_reasons: [] };
const noop = () => {};

function view(data: NonPrivateAccounts = base, extra: Partial<{ draft: NonPrivateDraft; draftError: string | null;
  msg: { ok: boolean; text: string } | null; summary: NonPrivateImport | null }> = {}) {
  return renderToStaticMarkup(
    <NonPrivateAccountsView data={data} draft={extra.draft ?? EMPTY_ACCOUNT_DRAFT} draftError={extra.draftError ?? null}
      busy={false} msg={extra.msg ?? null} summary={extra.summary ?? null}
      onDraft={noop} onAdd={noop} onRemove={noop} onImport={noop} />);
}

describe("accountDraftError", () => {
  it("fonte, account e categoria sono obbligatori", () => {
    expect(accountDraftError({ channel: "", handle: "corriere", category: "testata", note: "" })).toBe("Indica la fonte (es. Twitter).");
    expect(accountDraftError({ channel: "Twitter", handle: " @ ", category: "testata", note: "" })).toBe("Indica l'account.");
    expect(accountDraftError({ channel: "Twitter", handle: "corriere", category: "", note: "" })).toBe("Scegli la categoria.");
    expect(accountDraftError({ channel: "Twitter", handle: "corriere", category: "testata", note: "x".repeat(201) })).toBe("La nota non può superare 200 caratteri.");
    expect(accountDraftError({ channel: " Twitter ", handle: "@corriere", category: "testata", note: "" })).toBeNull();
  });
  it("lunghezze massime di fonte e account come il server", () => {
    expect(accountDraftError({ channel: "T".repeat(65), handle: "corriere", category: "testata", note: "" })).toBe("La fonte non può superare 64 caratteri.");
    expect(accountDraftError({ channel: "Twitter", handle: "c".repeat(101), category: "testata", note: "" })).toBe("L'account non può superare 100 caratteri.");
    expect(accountDraftError({ channel: "T".repeat(64), handle: "c".repeat(100), category: "testata", note: "" })).toBeNull();
  });
});

describe("importSummary", () => {
  it("riepiloga righe aggiunte, doppioni e righe non valide", () => {
    const esito = { ...base, added: 2, duplicates: 1, invalid: [{ line: 4, error: "Categoria obbligatoria" }] };
    expect(importSummary(esito)).toBe("Caricamento concluso: 2 voci aggiunte, 1 doppione ignorato, 1 riga non valida.");
    expect(importSummary({ ...esito, added: 1, duplicates: 0, invalid: [] }))
      .toBe("Caricamento concluso: 1 voce aggiunta, 0 doppioni ignorati, 0 righe non valide.");
  });
});

describe("NonPrivateAccountsView", () => {
  it("mostra la tabella con fonte, account, categoria, nota, chi e quando, e l'avviso sul ricalcolo", () => {
    const html = view();
    for (const th of ["Fonte", "Account", "Categoria", "Nota", "Inserito da", "Data"]) expect(html).toContain(`>${th}</th>`);
    expect(html).toContain(">Twitter</td>");
    expect(html).toContain(">@Corriere</td>");
    expect(html).toContain(">Testata o giornalista</td>");
    expect(html).toContain(">quotidiano nazionale</td>");
    expect(html).toContain(">Anna</td>");
    expect(html.match(/<tr/g)?.length).toBe(3);                       // intestazione e due voci
    expect(html).toContain("Dopo una modifica serve «Ricalcola»");
    expect(html).toContain("ruolo pubblico o professionale");
    expect(html).toContain('aria-label="Rimuovi @Corriere (Twitter) dagli account non privati"');
    expect(html).not.toContain('role="alert"');
  });
  it("modulo di aggiunta: campi etichettati e categoria obbligatoria tra quelle ammesse", () => {
    const html = view();
    expect(html).toContain('<label for="npa-channel"');
    expect(html).toContain('<label for="npa-handle"');
    expect(html).toContain('<label for="npa-category"');
    expect(html).toContain('<label for="npa-note"');
    expect(html).toContain('<select id="npa-category" name="category" required=""');
    expect(html).toContain('<option value="" selected="">Scegli…</option>');
    for (const c of CATEGORIES) expect(html).toContain(`<option value="${c.id}">${c.label}</option>`);
    expect(html).toContain(">Aggiungi<");
    expect(html).toContain('<label for="npa-file"');
    expect(html).toContain('type="file"');
    expect(html).toContain("fonte, account, categoria, nota");
  });
  it("voce non valida: messaggio annunciato", () => {
    const html = view(base, { draftError: "Scegli la categoria." });
    expect(html).toContain('<p id="npa-err" role="alert"');
    expect(html).toContain("Scegli la categoria.");
  });
  it("elenco vuoto: lo dice e spiega l'effetto", () => {
    const html = view({ ...base, items: [] });
    expect(html).toContain("Nessun account in elenco");
    expect(html).not.toContain("<table");
  });
  it("riepilogo del caricamento da CSV con le righe non valide", () => {
    const summary: NonPrivateImport = { ...base, added: 2, duplicates: 2,
      invalid: [{ line: 4, error: "Categoria obbligatoria: una tra testata, azienda." }, { line: 5, error: "Fonte mancante." }] };
    const html = view(base, { summary });
    expect(html).toContain("Caricamento concluso: 2 voci aggiunte, 2 doppioni ignorati, 2 righe non valide.");
    expect(html).toContain("Riga 4: Categoria obbligatoria: una tra testata, azienda.");
    expect(html).toContain("Riga 5: Fonte mancante.");
  });
  it("esito di un'operazione annunciato", () => {
    expect(view(base, { msg: { ok: true, text: "Voce aggiunta." } })).toContain('<span role="status" class="text-xs text-pos">Voce aggiunta.</span>');
    expect(view(base, { msg: { ok: false, text: "Errore" } })).toContain('<span role="alert"');
  });
  it("sola lettura per chi non è Supervisore: niente aggiunta, rimozione né caricamento", () => {
    const html = view({ ...base, editable: false });
    expect(html).not.toContain(">Aggiungi<");
    expect(html).not.toContain("Rimuovi");
    expect(html).not.toContain('type="file"');
    expect(html).toContain("Solo il RepTech Supervisor può modificare l&#x27;elenco.");
    expect(html).toContain(">@Corriere</td>");
  });
});

describe("NonPrivateAccountsView: dati da ricalcolare", () => {
  it("nessun avviso quando i dati sono aggiornati", () => {
    expect(view()).not.toContain("Dati da ricalcolare");
  });
  it("dopo una modifica all'elenco l'avviso dice il motivo", () => {
    const html = view({ ...base, pending_recalc: true,
      pending_reasons: [{ id: "elenco", label: "elenco account non privati modificato" }] });
    expect(html).toContain('role="status"');
    expect(html).toContain("Dati da ricalcolare: elenco account non privati modificato.");
    expect(html).toContain("Premi «Ricalcola»");
  });
});

import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ThemeEditor, ThemeEditorView, initialEditorThemes, type ViewProps } from "./ThemeEditor";
import type { Theme } from "@/api";

const noop = () => {};
const theme = (id: string, name: string, keywords: string[]) => ({ id, name, keywords } as unknown as Theme);

function view(over: Partial<ViewProps> = {}): string {
  const props: ViewProps = {
    themes: [{ key: "k0", name: "", keywords: [] }], errors: [], preview: null, previewing: false, previewError: null,
    phase: { kind: "idle" }, drafts: {}, suggestions: {}, freq: null, suggestingKey: null, freqLoading: false, suggestError: null,
    activeKey: "k0", canSave: false, ...over,
    on: { rename: noop, draft: noop, addKeywords: noop, removeKeyword: noop, addTheme: noop, removeTheme: noop, suggest: noop,
      pickSuggestion: noop, loadFreq: noop, pickFreq: noop, preview: noop, save: noop, retry: noop, cancel: noop, focusTheme: noop },
  };
  return renderToStaticMarkup(<ThemeEditorView {...props} />);
}

describe("ThemeEditor", () => {
  it("initial state shows names and removable keyword chips", () => {
    const themes = initialEditorThemes([theme("a", "Prezzi", ["costo", "caro"]), theme("b", "Servizio", ["attesa"])]);
    const html = view({ themes, canSave: true });
    expect(html).toContain('value="Prezzi"');
    expect(html).toContain('value="Servizio"');
    expect(html).toContain("Togli la parola costo");
    expect(html).toContain("Togli la parola attesa");
    expect(html).toContain("Modifica i temi");
    expect(html).toContain("Aggiungi parole (separate da virgola)");
    expect(html).toContain("Suggerisci parole");
    expect(html).toContain("Aggiungi tema");
    expect(html).toContain("Anteprima copertura");
    expect(html).toContain("Salva temi");
  });

  it("empty state: one empty theme, title and frequent words entry point", () => {
    const html = renderToStaticMarkup(<ThemeEditor projectId={1} initial={null} onSaved={noop} onCancel={noop} />);
    expect(html).toContain("Crea i temi a mano");
    expect(html).toContain("Parole frequenti nel progetto");
    expect((html.match(/aria-label="Nome del tema/g) ?? []).length).toBe(1);
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Salva temi/);
  });

  it("the word «AI» only appears in the fixed note", () => {
    const themes = initialEditorThemes([theme("a", "Prezzi", ["costo"])]);
    const html = view({ themes, canSave: true });
    const text = html.replace(/<[^>]+>/g, " ");
    const note = "Nessuna AI: i temi assegnano le mention che contengono almeno una parola chiave (parola intera, maiuscole indifferenti).";
    expect(text).toContain(note);
    expect(text.replace(note, "")).not.toMatch(/\bAI\b/);
    expect(html).not.toMatch(/aria-label="[^"]*\bAI\b/);
  });

  it("errors are role=alert and linked by aria-describedby", () => {
    const themes = initialEditorThemes([theme("a", "", ["costo"])]);
    const html = view({ themes, errors: [{ key: "k0", text: "Il tema ha bisogno di un nome." }, { key: "", text: "Serve almeno un tema." }] });
    expect(html).toContain('role="alert"');
    expect(html).toContain("Il tema ha bisogno di un nome.");
    expect(html).toContain("Serve almeno un tema.");
    expect(html).toMatch(/aria-describedby="[^"]*theme-err-k0/);
    expect(html).toContain('id="theme-err-k0"');
  });

  it("preview shows coverage, per-theme counts and Italian warnings", () => {
    const themes = initialEditorThemes([theme("a", "Prezzi", ["banca"])]);
    const html = view({
      themes, canSave: true,
      preview: { total: 1000, classified: 630, pct: 63, themes: [{ id: "a", name: "Prezzi", count: 630, pct: 63 }],
        warnings: [{ theme_id: "a", keyword: "banca", code: "generic", share: 0.63 }], sample_size: 1000, exact: true },
    });
    expect(html).toContain("classifichi il 63% delle mention");
    expect(html).toContain("Prezzi");
    expect(html).toContain("630");
    expect(html).toContain("«banca» compare in più del 50% dei testi");
  });

  it("applying phase is a role=status message; timeout offers Riprova", () => {
    const a = view({ phase: { kind: "applying" } });
    expect(a).toMatch(/role="status"[^>]*>[^<]*Applico i temi a tutte le mention…/);
    const t = view({ phase: { kind: "timeout" } });
    expect(t).toContain("Riprova");
  });

  it("no nested interactive elements", () => {
    const themes = initialEditorThemes([theme("a", "Prezzi", ["costo"])]);
    const html = view({ themes, canSave: true });
    expect(html).not.toMatch(/<button[^>]*>(?:(?!<\/button>).)*<(button|a|input)\b/s);
  });

  it("cancel asks for a second click only when confirming", () => {
    expect(view({})).toContain(">Annulla<");
    const h = view({ confirmingCancel: true });
    expect(h).toContain("Conferma di scartare");
    expect(h).toContain("Continua a modificare");
  });
  it("per-theme errors are not role=alert while typing (showErrors=false)", () => {
    const themes = [{ key: "k0", name: "A", keywords: [] }];
    const errors = [{ key: "k0", keyword: null, code: "no_keywords", text: "Serve almeno una parola chiave" }] as never;
    expect(view({ themes, errors, showErrors: false })).not.toContain('role="alert"');
  });
});

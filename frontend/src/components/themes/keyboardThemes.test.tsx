import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ThemeEditorView, initialEditorThemes, keywordRemoveLabel, type ViewProps } from "./ThemeEditor";
import { ThemeDiscoveryView } from "./ThemeDiscovery";
import { ThemesEditButton } from "./ThemesParts";
import { toProposals } from "@/lib/discoverThemes";
import type { DiscoveredThemes, Theme } from "@/api";

const noop = () => {};
const theme = (id: string, name: string, keywords: string[]) => ({ id, name, keywords } as unknown as Theme);
function editor(themes: ViewProps["themes"], over: Partial<ViewProps> = {}): string {
  const props: ViewProps = {
    themes, errors: [], preview: null, previewing: false, previewError: null,
    phase: { kind: "idle" }, drafts: {}, suggestions: {}, freq: null, suggestingKey: null, freqLoading: false, suggestError: null,
    activeKey: "k0", canSave: true, ...over,
    on: { rename: noop, draft: noop, addKeywords: noop, removeKeyword: noop, addTheme: noop, removeTheme: noop, suggest: noop,
      pickSuggestion: noop, loadFreq: noop, pickFreq: noop, preview: noop, save: noop, retry: noop, cancel: noop, focusTheme: noop },
  };
  return renderToStaticMarkup(<ThemeEditorView {...props} />);
}

describe("theme editor: keyboard and screen reader", () => {
  it("the same word in two themes has two different «remove» names", () => {
    const h = editor(initialEditorThemes([theme("a", "Prezzi", ["costo"]), theme("b", "Bollette", ["costo"])]));
    expect(h).toContain('aria-label="Togli la parola costo dal tema Prezzi"');
    expect(h).toContain('aria-label="Togli la parola costo dal tema Bollette"');
    expect(keywordRemoveLabel("costo", "  ", 2)).toBe("Togli la parola costo dal tema 3");
  });
  it("the editor title can take the focus (it gets it when the editor opens)", () => {
    const h = editor(initialEditorThemes([theme("a", "Prezzi", ["costo"])]));
    const h2 = h.match(/<h2[^>]*>Modifica i temi<\/h2>/)![0];
    expect(h2).toContain('tabindex="-1"');
    expect(h2).toContain("data-editor-title");
  });
  it("discovery: «remove word» names the proposal; «Scopri» is marked to take the focus back", () => {
    const result: DiscoveredThemes = { sample: 10, exact: true, coverage_total: 4, method: "statistical",
      themes: [{ name: "bolletta", keywords: ["costo"], coverage: 3, subthemes: [] }, { name: "prezzi", keywords: ["costo"], coverage: 2, subthemes: [] }] };
    const h = renderToStaticMarkup(<ThemeDiscoveryView loading={false} error={null} result={result} proposals={toProposals(result)} notice={null}
      on={{ discover: noop, act: noop, add: noop, close: noop }} />);
    expect(h).toContain('aria-label="Togli la parola costo da il tema bolletta"');
    expect(h).toContain('aria-label="Togli la parola costo da il tema prezzi"');
    expect(h).toContain("data-discover-btn");
  });
  it("«Modifica a mano» takes the focus back while the flag is set, and not after it is cleared", () => {
    const flag = { current: true };
    const focused: string[] = [];
    // the callback ref runs on mount: emulate it with a fake element
    const el = { focus: () => focused.push("x") } as unknown as HTMLButtonElement;
    const btn = ThemesEditButton({ onClick: noop, takeFocus: flag }) as unknown as { ref: (e: HTMLButtonElement | null) => void };
    btn.ref(el);          // first mount, with the old data
    btn.ref(null);        // unmounted by the loading skeleton
    btn.ref(el);          // mounted again with the reloaded themes
    expect(focused).toEqual(["x", "x"]);
    flag.current = false; // ThemesPanel clears it once the themes are on screen
    btn.ref(el);
    expect(focused).toEqual(["x", "x"]);
  });
});

describe("buttons that start a slow task keep the keyboard focus", () => {
  it("«Scopri temi dai dati» while loading is aria-disabled, not disabled (disabled would drop the focus to the page)", () => {
    const h = renderToStaticMarkup(<ThemeDiscoveryView loading error={null} result={null} proposals={[]} notice={null}
      on={{ discover: noop, act: noop, add: noop, close: noop }} />);
    const btn = h.match(/<button[^>]*data-discover-btn[^>]*>/)![0];
    expect(btn).toContain('aria-disabled="true"');
    expect(btn).not.toMatch(/\sdisabled=""/);
  });
  it("«Mostra le parole più frequenti» while loading is aria-disabled", () => {
    const h = editor(initialEditorThemes([theme("a", "Prezzi", ["costo"])]), { freqLoading: true });
    const btn = h.match(/<button[^>]*>Cerco…<\/button>/)![0];
    expect(btn).toContain('aria-disabled="true"');
    expect(btn).not.toMatch(/\sdisabled=""/);
  });
});

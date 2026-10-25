import { describe, expect, test } from "vitest";
import {
  coverageText, editorReducer, serverErrorsToEditor, toPayload, validateEditor, warningText,
  LIMITS, type EditorTheme,
} from "./themeEditor";

const load = (items: { id: string; name: string; keywords?: string[] }[]) =>
  editorReducer([], { type: "load", themes: items });
const T = (key: string, name: string, keywords: string[], id?: string): EditorTheme => ({ key, name, keywords, ...(id ? { id } : {}) });

describe("reducer", () => {
  test("load maps server themes, assigning unique keys and keeping ids", () => {
    const s = load([{ id: "a", name: "A", keywords: ["alfa"] }, { id: "b", name: "B" }]);
    expect(s.map((t) => t.id)).toEqual(["a", "b"]);
    expect(s[1].keywords).toEqual([]);
    expect(new Set(s.map((t) => t.key)).size).toBe(2);
  });
  test("add_theme appends an empty theme without id and with a new key", () => {
    const s = editorReducer(load([{ id: "a", name: "A" }]), { type: "add_theme" });
    expect(s).toHaveLength(2);
    expect(s[1]).toMatchObject({ name: "", keywords: [] });
    expect(s[1].id).toBeUndefined();
    expect(s[1].key).not.toBe(s[0].key);
  });
  test("add_theme after removing the last never reuses a live key", () => {
    let s = load([{ id: "a", name: "A" }, { id: "b", name: "B" }]);
    s = editorReducer(s, { type: "remove_theme", key: s[0].key });
    s = editorReducer(s, { type: "add_theme" });
    expect(new Set(s.map((t) => t.key)).size).toBe(2);
  });
  test("remove_theme drops it", () => {
    const s = load([{ id: "a", name: "A" }, { id: "b", name: "B" }]);
    expect(editorReducer(s, { type: "remove_theme", key: s[0].key }).map((t) => t.id)).toEqual(["b"]);
  });
  test("rename changes only the name", () => {
    const s = load([{ id: "a", name: "A", keywords: ["alfa"] }]);
    const r = editorReducer(s, { type: "rename", key: s[0].key, name: "Nuovo" });
    expect(r[0]).toMatchObject({ id: "a", name: "Nuovo", keywords: ["alfa"] });
  });
  test("add_keywords splits on commas and newlines, trims, collapses spaces", () => {
    const s = load([{ id: "a", name: "A" }]);
    const r = editorReducer(s, { type: "add_keywords", key: s[0].key, text: " uno ,due  parole\ntre,, \n" });
    expect(r[0].keywords).toEqual(["uno", "due parole", "tre"]);
  });
  test("add_keywords merges duplicates ignoring case, also against existing", () => {
    const s = load([{ id: "a", name: "A", keywords: ["Città"] }]);
    const r = editorReducer(s, { type: "add_keywords", key: s[0].key, text: "città, NUOVA, nuova" });
    expect(r[0].keywords).toEqual(["Città", "NUOVA"]);
  });
  test("remove_keyword removes one word", () => {
    const s = load([{ id: "a", name: "A", keywords: ["x1x", "y2y"] }]);
    expect(editorReducer(s, { type: "remove_keyword", key: s[0].key, keyword: "x1x" })[0].keywords).toEqual(["y2y"]);
  });
  test("actions on an unknown key leave the state unchanged", () => {
    const s = load([{ id: "a", name: "A" }]);
    expect(editorReducer(s, { type: "rename", key: "zzz", name: "q" })).toEqual(s);
    expect(editorReducer(s, { type: "add_keywords", key: "zzz", text: "abc" })).toEqual(s);
  });
});

describe("validateEditor", () => {
  const texts = (s: EditorTheme[]) => validateEditor(s).errors.map((e) => e.text);
  test("constants mirror the server", () => {
    expect(LIMITS).toEqual({ maxThemes: 20, maxKeywords: 30, kwMin: 3, kwMax: 60, nameMax: 60 });
  });
  test("valid state", () => {
    expect(validateEditor([T("k0", "Prezzi", ["costo", "prezzo"])])).toEqual({ ok: true, errors: [] });
  });
  test("no themes", () => {
    const v = validateEditor([]);
    expect(v.ok).toBe(false);
    expect(v.errors).toEqual([{ key: "", text: "Serve almeno un tema." }]);
  });
  test("too many themes", () => {
    const s = Array.from({ length: 21 }, (_, i) => T(`k${i}`, `T${i}`, ["parola"]));
    expect(texts(s)).toContain("Massimo 20 temi (ne hai inviati 21).");
  });
  test("empty name", () => expect(texts([T("k0", "  ", ["parola"])])).toEqual(["Il tema ha bisogno di un nome."]));
  test("name too long", () => expect(texts([T("k0", "x".repeat(61), ["parola"])])).toEqual(["Il nome supera 60 caratteri."]));
  test("duplicate name ignoring case, reported on the second", () => {
    const v = validateEditor([T("k0", "Prezzi", ["costo"]), T("k1", "prezzi", ["costo"])]);
    expect(v.errors).toEqual([{ key: "k1", text: "Esiste già un tema chiamato «prezzi»." }]);
  });
  test("no keywords", () => expect(texts([T("k0", "A", [])])).toEqual(["Il tema ha bisogno di almeno una parola chiave."]));
  test("too many keywords", () => {
    const kws = Array.from({ length: 31 }, (_, i) => `parola${i}`);
    expect(texts([T("k0", "A", kws)])).toEqual(["Massimo 30 parole chiave per tema."]);
  });
  test("keyword too short, with keyword attached", () => {
    const v = validateEditor([T("k0", "A", ["ab", "okok"])]);
    expect(v.errors).toEqual([{ key: "k0", keyword: "ab", text: "«ab» è troppo corta (minimo 3 caratteri)." }]);
  });
  test("keyword too long", () => {
    const k = "y".repeat(61);
    expect(validateEditor([T("k0", "A", [k])]).errors[0]).toMatchObject({ key: "k0", keyword: k, text: "La parola supera 60 caratteri." });
  });
  test("control characters in a keyword", () => {
    expect(texts([T("k0", "A", ["ab\u0007cd"])])).toEqual(["La parola contiene caratteri non validi."]);
  });
  test("stopwords are NOT checked client-side (server only)", () => {
    expect(validateEditor([T("k0", "A", ["della"])]).ok).toBe(true);
  });
});

describe("toPayload", () => {
  test("drops key, keeps id only when present, trims", () => {
    const p = toPayload([T("k0", " Prezzi ", ["costo"], "prezzi"), T("k1", "Nuovo", ["xyz1"])]);
    expect(p).toEqual([{ id: "prezzi", name: "Prezzi", keywords: ["costo"] }, { name: "Nuovo", keywords: ["xyz1"] }]);
    expect(p.every((t) => !("key" in t))).toBe(true);
  });
});

describe("coverageText", () => {
  test("exact", () => {
    expect(coverageText({ pct: 42.0, exact: true, sample_size: 500 })).toBe("Con queste parole chiave classifichi il 42% delle mention");
  });
  test("sampled, Italian thousands", () => {
    expect(coverageText({ pct: 41.6, exact: false, sample_size: 3000 }))
      .toBe("Con queste parole chiave classifichi circa il 42% delle mention (stima su 3.000 mention)");
  });
});

describe("serverErrorsToEditor", () => {
  const state = [T("k0", "A", ["abc"]), T("k5", "B", ["de"])];
  test("maps theme index to key and keeps keyword", () => {
    const out = serverErrorsToEditor([
      { theme: 1, keyword: "de", code: "keyword_too_short", text: "«de» è troppo corta" },
      { theme: 0, keyword: null, code: "name_empty", text: "Il tema ha bisogno di un nome." },
    ], state);
    expect(out).toEqual([
      { key: "k5", keyword: "de", text: "«de» è troppo corta" },
      { key: "k0", text: "Il tema ha bisogno di un nome." },
    ]);
  });
  test("global codes and out-of-range indexes map to the empty key", () => {
    const out = serverErrorsToEditor([
      { theme: 0, keyword: null, code: "no_themes", text: "Serve almeno un tema." },
      { theme: 0, keyword: null, code: "too_many_themes", text: "Massimo 20 temi" },
      { theme: 9, keyword: null, code: "name_invalid", text: "Nome non valido" },
    ], state);
    expect(out.map((e) => e.key)).toEqual(["", "", ""]);
  });
});

describe("warningText", () => {
  test("every code the backend emits", () => {
    expect(warningText("short", { keyword: "gol" })).toBe("«gol» è molto corta: potrebbe comparire dentro altri contesti.");
    expect(warningText("generic", { keyword: "casa", share: 0.62 }))
      .toBe("«casa» compare in più del 50% dei testi: classificherebbe quasi tutto.");
    expect(warningText("brand", { keyword: "eni" })).toBe("«eni» è un brand tracciato: usa i brand per confrontarli, non come tema.");
    expect(warningText("apostrophe", { keyword: "l'acqua", variant: "l’acqua" }))
      .toBe("«l'acqua»: salvo anche la forma con l’apostrofo tipografico («l’acqua»), così trovo entrambe le scritture.");
    expect(warningText("apostrophe", { keyword: "l'acqua" }))
      .toBe("«l'acqua»: salvo anche la forma con l’apostrofo tipografico, così trovo entrambe le scritture.");
    expect(warningText("shared", { keyword: "latte" })).toBe("«latte» è usata in più temi: le mention che la contengono contano in tutti.");
  });
  test("unknown code falls back to a generic sentence", () => {
    expect(warningText("boh", { keyword: "x" })).toBe("Attenzione alla parola «x».");
  });
});


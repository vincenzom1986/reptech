// Logica pura dell'editor dei temi a mano (nessuna AI, nessun DOM). Le costanti e i messaggi
// replicano il validatore del server (backend/app/metrics/theme_manual.py): il server resta la
// fonte di verità; qui servono solo messaggi immediati. Le stopword restano SOLO sul server.
import { formatInt } from "@/lib/formatNumber";
import type { ManualThemeInput, ThemeServerError } from "@/api";

export const LIMITS = { maxThemes: 20, maxKeywords: 30, kwMin: 3, kwMax: 60, nameMax: 60 } as const;

export type EditorTheme = { key: string; id?: string; name: string; keywords: string[] };
export type EditorError = { key: string; keyword?: string; text: string };

type LoadItem = { id: string; name: string; keywords?: string[] };
export type EditorAction =
  | { type: "load"; themes: LoadItem[] }
  | { type: "add_theme" }
  | { type: "remove_theme"; key: string }
  | { type: "rename"; key: string; name: string }
  | { type: "add_keywords"; key: string; text: string }
  | { type: "remove_keyword"; key: string; keyword: string }
  /** append new themes (from the data discovery); `replaceBlank` first drops the untouched empty starter theme */
  | { type: "append"; themes: { name: string; keywords: string[] }[]; replaceBlank?: boolean };

const keyNum = (k: string) => { const n = Number(k.slice(1)); return Number.isFinite(n) ? n : -1; };
const nextKey = (state: EditorTheme[]) => `k${Math.max(-1, ...state.map((t) => keyNum(t.key))) + 1}`;

/** Spezza su virgola / a capo, toglie spazi (anche interni doppi), scarta i vuoti. */
function splitKeywords(text: string): string[] {
  return text.split(/[,\n\r]+/).map((s) => s.replace(/\s+/g, " ").trim()).filter(Boolean);
}

/** the untouched starter theme of an empty editor: no id, no name, no keywords */
export const isBlankTheme = (t: EditorTheme) => !t.id && !t.name.trim() && t.keywords.length === 0;

export function editorReducer(state: EditorTheme[], action: EditorAction): EditorTheme[] {
  switch (action.type) {
    case "append": {
      let out = action.replaceBlank ? state.filter((t) => !isBlankTheme(t)) : [...state];
      for (const t of action.themes) {
        const seen = new Set<string>();
        const keywords = t.keywords.filter((k) => { const l = k.toLowerCase(); if (seen.has(l)) return false; seen.add(l); return true; });
        out = [...out, { key: nextKey(out), name: t.name, keywords }];
      }
      return out;
    }
    case "load":
      return action.themes.map((t, i) => ({ key: `k${i}`, id: t.id, name: t.name, keywords: [...(t.keywords ?? [])] }));
    case "add_theme":
      return [...state, { key: nextKey(state), name: "", keywords: [] }];
    case "remove_theme":
      return state.filter((t) => t.key !== action.key);
    case "rename":
      return state.map((t) => (t.key === action.key ? { ...t, name: action.name } : t));
    case "add_keywords":
      return state.map((t) => {
        if (t.key !== action.key) return t;
        const seen = new Set(t.keywords.map((k) => k.toLowerCase()));
        const added: string[] = [];
        for (const k of splitKeywords(action.text)) {
          if (seen.has(k.toLowerCase())) continue;
          seen.add(k.toLowerCase());
          added.push(k);
        }
        return { ...t, keywords: [...t.keywords, ...added] };
      });
    case "remove_keyword":
      return state.map((t) => (t.key === action.key ? { ...t, keywords: t.keywords.filter((k) => k !== action.keyword) } : t));
  }
}

// eslint-disable-next-line no-control-regex
const CONTROL = /[\x00-\x1f\x7f-\x9f]/;

export function validateEditor(state: EditorTheme[]): { ok: boolean; errors: EditorError[] } {
  const errors: EditorError[] = [];
  if (state.length === 0) {
    errors.push({ key: "", text: "Serve almeno un tema." });
    return { ok: false, errors };
  }
  if (state.length > LIMITS.maxThemes) {
    errors.push({ key: "", text: `Massimo ${LIMITS.maxThemes} temi (ne hai inviati ${state.length}).` });
  }
  const names = new Set<string>();
  for (const t of state) {
    const name = t.name.replace(/\s+/g, " ").trim();
    if (!name) errors.push({ key: t.key, text: "Il tema ha bisogno di un nome." });
    else if (name.length > LIMITS.nameMax) errors.push({ key: t.key, text: `Il nome supera ${LIMITS.nameMax} caratteri.` });
    else if (names.has(name.toLowerCase())) errors.push({ key: t.key, text: `Esiste già un tema chiamato «${name}».` });
    if (name) names.add(name.toLowerCase());

    if (t.keywords.length === 0) {
      errors.push({ key: t.key, text: "Il tema ha bisogno di almeno una parola chiave." });
      continue;
    }
    if (t.keywords.length > LIMITS.maxKeywords) {
      errors.push({ key: t.key, text: `Massimo ${LIMITS.maxKeywords} parole chiave per tema.` });
    }
    for (const k of t.keywords) {
      if (k.length > LIMITS.kwMax) errors.push({ key: t.key, keyword: k, text: `La parola supera ${LIMITS.kwMax} caratteri.` });
      else if (CONTROL.test(k)) errors.push({ key: t.key, keyword: k, text: "La parola contiene caratteri non validi." });
      else if (k.length < LIMITS.kwMin) errors.push({ key: t.key, keyword: k, text: `«${k}» è troppo corta (minimo ${LIMITS.kwMin} caratteri).` });
    }
  }
  return { ok: errors.length === 0, errors };
}

/** Corpo da inviare al server: niente `key` (solo dell'editor); `id` solo per i temi già esistenti. */
export function toPayload(state: EditorTheme[]): ManualThemeInput[] {
  return state.map((t) => ({
    ...(t.id ? { id: t.id } : {}),
    name: t.name.trim(),
    keywords: [...t.keywords],
  }));
}

export function coverageText(p: { pct: number; exact: boolean; sample_size: number }): string {
  const pct = `${formatInt(p.pct)}%`;
  return p.exact
    ? `Con queste parole chiave classifichi il ${pct} delle mention`
    : `Con queste parole chiave classifichi circa il ${pct} delle mention (stima su ${formatInt(p.sample_size)} mention)`;
}

const GLOBAL_CODES = new Set(["no_themes", "too_many_themes"]);

/** Errori 422 del server -> errori dell'editor: l'indice del tema diventa la `key` (vuota = errore generale). */
export function serverErrorsToEditor(errors: ThemeServerError[], state: EditorTheme[]): EditorError[] {
  return errors.map((e) => {
    const key = GLOBAL_CODES.has(e.code) ? "" : state[e.theme]?.key ?? "";
    return e.keyword ? { key, keyword: e.keyword, text: e.text } : { key, text: e.text };
  });
}

/** Avviso (non bloccante) del server -> frase italiana. */
export function warningText(code: string, detail: { keyword?: string; share?: number; variant?: string } = {}): string {
  const k = detail.keyword ?? "";
  switch (code) {
    case "short": return `«${k}» è molto corta: potrebbe comparire dentro altri contesti.`;
    case "generic": return `«${k}» compare in più del 50% dei testi: classificherebbe quasi tutto.`;
    case "brand": return `«${k}» è un brand tracciato: usa i brand per confrontarli, non come tema.`;
    case "apostrophe": return `«${k}»: salvo anche la forma con l’apostrofo tipografico${detail.variant ? ` («${detail.variant}»)` : ""}, così trovo entrambe le scritture.`;
    case "shared": return `«${k}» è usata in più temi: le mention che la contengono contano in tutti.`;
    default: return k ? `Attenzione alla parola «${k}».` : "Attenzione.";
  }
}


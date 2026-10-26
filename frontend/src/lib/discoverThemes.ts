// Logica pura della «Scoperta dei temi dai dati» (nessuna AI, nessun DOM): proposte del server
// -> elenco con spunta modificabile -> bozze da aggiungere all'editor dei temi a mano (non salva).
import type { DiscoveredThemes } from "@/api";
import { formatInt } from "@/lib/formatNumber";
import { LIMITS, isBlankTheme, type EditorTheme } from "@/lib/themeEditor";

export type ProposalPart = { name: string; keywords: string[]; coverage: number; picked: boolean };
export type Proposal = ProposalPart & { subthemes: ProposalPart[] };
export type ThemeDraft = { name: string; keywords: string[] };

const norm = (s: string) => s.replace(/\s+/g, " ").trim();

/** trim, case-insensitive dedupe, drop words the editor would refuse (too short/long), cap per theme */
export function cleanKeywords(list: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of list ?? []) {
    const k = norm(String(raw ?? ""));
    if (k.length < LIMITS.kwMin || k.length > LIMITS.kwMax || seen.has(k.toLowerCase())) continue;
    seen.add(k.toLowerCase());
    out.push(k);
    if (out.length >= LIMITS.maxKeywords) break;
  }
  return out;
}

/** server answer -> editable proposals: themes ticked, subthemes not (they are optional extra themes) */
export function toProposals(res: DiscoveredThemes): Proposal[] {
  return (res.themes ?? []).map((t) => ({
    name: norm(t.name ?? ""), keywords: cleanKeywords(t.keywords), coverage: t.coverage ?? 0, picked: true,
    subthemes: (t.subthemes ?? []).map((s) => ({
      name: norm(s.name ?? ""), keywords: cleanKeywords(s.keywords), coverage: s.coverage ?? 0, picked: false,
    })),
  }));
}

/** which entry: a theme (`sub` absent) or one of its subthemes */
export type ProposalPath = { i: number; sub?: number };
export type ProposalAction =
  | ({ type: "toggle" } & ProposalPath)
  | ({ type: "rename"; name: string } & ProposalPath)
  | ({ type: "remove_keyword"; keyword: string } & ProposalPath);

function update(state: Proposal[], path: ProposalPath, fn: (p: ProposalPart) => ProposalPart): Proposal[] {
  return state.map((t, i) => {
    if (i !== path.i) return t;
    if (path.sub == null) return { ...t, ...fn(t) };
    return { ...t, subthemes: t.subthemes.map((s, j) => (j === path.sub ? fn(s) : s)) };
  });
}

export function proposalsReducer(state: Proposal[], a: ProposalAction): Proposal[] {
  switch (a.type) {
    case "toggle": return update(state, a, (p) => ({ ...p, picked: !p.picked }));
    case "rename": return update(state, a, (p) => ({ ...p, name: a.name }));
    case "remove_keyword": return update(state, a, (p) => ({ ...p, keywords: p.keywords.filter((k) => k !== a.keyword) }));
  }
}

/** ticked themes and ticked subthemes (each subtheme becomes a theme of its own), in list order */
export function pickedDrafts(state: Proposal[]): ThemeDraft[] {
  const out: ThemeDraft[] = [];
  for (const t of state) {
    if (t.picked) out.push({ name: norm(t.name), keywords: [...t.keywords] });
    for (const s of t.subthemes) if (s.picked) out.push({ name: norm(s.name), keywords: [...s.keywords] });
  }
  return out;
}

export const pickedCount = (state: Proposal[]) => pickedDrafts(state).length;

export type MergePlan = {
  add: ThemeDraft[];
  /** names already in the editor (or ticked twice): not added */
  duplicates: string[];
  /** ticked entries without a name or without valid keywords */
  incomplete: number;
  /** beyond the editor limit of themes */
  overLimit: number;
  /** the editor only had its empty starter theme: it is replaced */
  replaceBlank: boolean;
};

/** what «Aggiungi all'editor» will do, without touching the editor: no duplicate names (case-insensitive), the theme limit respected */
export function planMerge(current: EditorTheme[], drafts: ThemeDraft[], limit: number = LIMITS.maxThemes): MergePlan {
  const replaceBlank = current.length > 0 && current.every(isBlankTheme);
  const kept = replaceBlank ? [] : current;
  const names = new Set(kept.map((t) => norm(t.name).toLowerCase()).filter(Boolean));
  const plan: MergePlan = { add: [], duplicates: [], incomplete: 0, overLimit: 0, replaceBlank };
  for (const d of drafts) {
    const name = norm(d.name);
    if (!name || d.keywords.length === 0) { plan.incomplete += 1; continue; }
    if (names.has(name.toLowerCase())) { plan.duplicates.push(name); continue; }
    if (kept.length + plan.add.length >= limit) { plan.overLimit += 1; continue; }
    names.add(name.toLowerCase());
    plan.add.push({ name, keywords: [...d.keywords] });
  }
  return plan;
}

const temi = (n: number) => (n === 1 ? "1 tema" : `${formatInt(n)} temi`);

/** Italian summary of a merge, read by screen readers (aria-live) */
export function mergeText(plan: MergePlan): string {
  const parts: string[] = [];
  parts.push(plan.add.length > 0
    ? (plan.add.length === 1
      ? "Aggiunto all'editor 1 tema: controllalo e premi «Salva temi»."
      : `Aggiunti all'editor ${temi(plan.add.length)}: controllali e premi «Salva temi».`)
    : "Nessun tema aggiunto all'editor.");
  if (plan.duplicates.length > 0) {
    parts.push(`Già presenti, non aggiunti: ${plan.duplicates.map((n) => `«${n}»`).join(", ")}.`);
  }
  if (plan.overLimit > 0) parts.push(`Oltre il limite di ${LIMITS.maxThemes} temi, non aggiunti: ${temi(plan.overLimit)}.`);
  if (plan.incomplete > 0) parts.push(`Senza nome o senza parole chiave, non aggiunti: ${temi(plan.incomplete)}.`);
  return parts.join(" ");
}

/** «12 mention del campione» when sampled, «12 mention» when the whole project was read */
export function coverageLabel(n: number, exact: boolean): string {
  return `${formatInt(n)} mention${exact ? "" : " del campione"}`;
}

/** header line: always says it is computed without AI; the sample size only when it is a sample */
export function methodLabel(res: { sample: number; exact: boolean }): string {
  return res.exact ? "Calcolato dai dati, senza AI" : `Calcolato dai dati, senza AI · campione di ${formatInt(res.sample)} mention`;
}

export function resultText(res: DiscoveredThemes): string {
  const n = res.themes?.length ?? 0;
  if (n === 0) return "Non ho trovato temi ricorrenti nei dati: prova a crearli a mano partendo dalle parole frequenti.";
  const pct = res.sample > 0 ? Math.round((res.coverage_total / res.sample) * 100) : 0;
  return `Trovati ${temi(n)}: insieme coprono ${coverageLabel(res.coverage_total, res.exact)} (${formatInt(pct)}%).`;
}

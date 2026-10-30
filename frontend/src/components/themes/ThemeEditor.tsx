import { useCallback, useEffect, useReducer, useRef, useState, type ReactNode } from "react";
import {
  getThemesStatus, previewManualThemes, saveManualThemes, suggestThemeKeywords,
  type SuggestedKeyword, type Theme, type ThemePreview,
} from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { formatInt } from "@/lib/formatNumber";
import {
  LIMITS, coverageText, editorReducer, serverErrorsToEditor, toPayload, validateEditor, warningText,
  type EditorError, type EditorTheme,
} from "@/lib/themeEditor";
import { createThemeSaveController, type SavePhase } from "@/lib/themeSaveController";
import { mergeText, planMerge, type ThemeDraft } from "@/lib/discoverThemes";
import { ThemeDiscovery } from "./ThemeDiscovery";

const NOTE = "Senza AI: un tema prende le mention che contengono almeno una sua parola chiave (parola intera, maiuscole indifferenti).";
const BLANK: EditorTheme[] = [{ key: "k0", name: "", keywords: [] }];

export function initialEditorThemes(initial: Theme[] | null): EditorTheme[] {
  if (!initial || initial.length === 0) return BLANK;
  return editorReducer([], { type: "load", themes: initial.map((t) => ({ id: t.id, name: t.name, keywords: t.keywords })) });
}

const msg = (e: unknown) => (e instanceof Error ? e.message : "Operazione non riuscita");

export interface ViewProps {
  themes: EditorTheme[];
  errors: EditorError[];
  preview: ThemePreview | null;
  previewing: boolean;
  previewError: string | null;
  phase: SavePhase;
  drafts: Record<string, string>;
  suggestions: Record<string, SuggestedKeyword[]>;
  freq: SuggestedKeyword[] | null;
  suggestingKey: string | null;
  freqLoading: boolean;
  suggestError: string | null;
  activeKey: string;
  canSave: boolean;
  /** unsaved edits: «Annulla» then asks a second click before discarding them */
  dirty?: boolean;
  confirmingCancel?: boolean;
  /** per-theme errors are announced (role=alert) only after a blur or a save attempt, not while typing; default true */
  showErrors?: boolean;
  /** «Scopri temi dai dati» block (free, no AI): shown above the themes */
  discovery?: ReactNode;
  on: {
    rename: (key: string, name: string) => void;
    draft: (key: string, text: string) => void;
    addKeywords: (key: string) => void;
    removeKeyword: (key: string, keyword: string) => void;
    addTheme: () => void;
    removeTheme: (key: string) => void;
    suggest: (key: string) => void;
    pickSuggestion: (key: string, term: string) => void;
    loadFreq: () => void;
    pickFreq: (term: string) => void;
    preview: () => void;
    save: () => void;
    retry: () => void;
    cancel: () => void;
    focusTheme: (key: string) => void;
    blurTheme?: () => void;
    keepEditing?: () => void;
  };
}

/** Usage: keywordRemoveLabel("costo", "Prezzi", 0) → "Togli la parola costo dal tema Prezzi".
 *  The same word can sit in two themes: the name says which one (unnamed theme → its number). */
export function keywordRemoveLabel(keyword: string, themeName: string, index: number): string {
  const name = themeName.trim();
  return `Togli la parola ${keyword} dal tema ${name || index + 1}`;
}

/** Presentational part (props only, no hooks): rendered statically in the tests. */
export function ThemeEditorView(p: ViewProps) {
  const { themes, errors, on } = p;
  const busy = p.phase.kind === "saving" || p.phase.kind === "applying";
  const isBlankStart = themes.length === 1 && !themes[0].id && !themes[0].name && themes[0].keywords.length === 0;
  const title = isBlankStart || themes.every((t) => !t.id) ? "Crea i temi a mano" : "Modifica i temi";
  const globalErrors = errors.filter((e) => e.key === "");
  const activeName = themes.find((t) => t.key === p.activeKey)?.name.trim();
  const phase = p.phase;

  return (
    <Card>
      <CardHeader>
        {/* tabIndex -1: the editor takes the focus when it opens (the «Modifica a mano» button that opened it is gone) */}
        <CardTitle tabIndex={-1} data-editor-title="" className="focus:outline-none">{title}</CardTitle>
        <p className="text-sm text-muted-foreground">{NOTE}</p>
      </CardHeader>
      <CardContent className="space-y-5">
        {p.discovery}
        <section aria-label="Parole frequenti nel progetto" className="space-y-2 rounded-lg border border-border p-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-medium">Parole frequenti nel progetto</h3>
            <Button type="button" size="sm" variant="outline" aria-disabled={p.freqLoading || undefined} onClick={() => { if (!p.freqLoading) on.loadFreq(); }}
              className={p.freqLoading ? "cursor-wait opacity-60" : undefined}>
              {p.freqLoading ? "Cerco…" : p.freq ? "Aggiorna" : "Mostra le parole più frequenti"}
            </Button>
          </div>
          {p.freq && p.freq.length === 0 && <p className="text-sm text-muted-foreground">Nessuna parola da suggerire per ora.</p>}
          {p.freq && p.freq.length > 0 && (
            <>
              <p className="text-xs text-muted-foreground">Cliccando una parola la aggiungi al tema «{activeName || "senza nome"}».</p>
              <ul className="flex flex-wrap gap-1.5">
                {p.freq.map((s) => (
                  <li key={s.term}>
                    <button type="button" aria-label={`Aggiungi la parola ${s.term}`} onClick={() => on.pickFreq(s.term)}
                      className="rounded-full border border-border bg-background px-2.5 py-0.5 text-xs hover:bg-accent">
                      + {s.term} · {formatInt(s.count)} mention
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        {globalErrors.length > 0 && (
          <div role="alert" className="text-sm text-neg">{globalErrors.map((e, i) => <p key={i}>{e.text}</p>)}</div>
        )}

        <div className="space-y-4">
          {themes.map((t, i) => {
            const mine = errors.filter((e) => e.key === t.key);
            const errId = `theme-err-${t.key}`;
            const bad = new Set(mine.map((e) => e.keyword).filter(Boolean) as string[]);
            const sugg = (p.suggestions[t.key] ?? []).filter((s) => !t.keywords.some((k) => k.toLowerCase() === s.term.toLowerCase()));
            return (
              <section key={t.key} aria-label={`Tema ${i + 1}`} className="space-y-2 rounded-lg border border-border p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    aria-label={`Nome del tema ${i + 1}`} className="w-56" placeholder="Nome del tema" maxLength={LIMITS.nameMax + 20}
                    data-theme-name={t.key} value={t.name} aria-invalid={mine.length > 0 || undefined}
                    aria-describedby={mine.length > 0 ? errId : undefined}
                    onFocus={() => on.focusTheme(t.key)} onBlur={() => on.blurTheme?.()} onChange={(e) => on.rename(t.key, e.target.value)}
                  />
                  <Button type="button" size="sm" variant="outline" disabled={busy || themes.length <= 1}
                    aria-label={t.name.trim() ? `Rimuovi il tema ${t.name.trim()}` : `Rimuovi il tema ${i + 1}`}
                    onClick={() => on.removeTheme(t.key)}>Rimuovi</Button>
                </div>

                {t.keywords.length > 0 && (
                  <ul className="flex flex-wrap gap-1.5" aria-label={`Parole chiave del tema ${i + 1}`}>
                    {t.keywords.map((k) => (
                      <li key={k}>
                        <button type="button" aria-label={keywordRemoveLabel(k, t.name, i)} disabled={busy} onClick={() => on.removeKeyword(t.key, k)}
                          className={`rounded-full border px-2.5 py-0.5 text-xs hover:bg-accent ${bad.has(k) ? "border-neg text-neg" : "border-border bg-background"}`}>
                          {k} ×
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    aria-label={`Aggiungi parole (separate da virgola) al tema ${i + 1}`} className="min-w-[14rem] flex-1"
                    placeholder="Aggiungi parole (separate da virgola)" data-theme-kw={t.key} value={p.drafts[t.key] ?? ""}
                    aria-describedby={mine.length > 0 ? errId : undefined}
                    onFocus={() => on.focusTheme(t.key)} onChange={(e) => on.draft(t.key, e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); on.addKeywords(t.key); } }}
                    onBlur={() => on.addKeywords(t.key)}
                  />
                  <Button type="button" size="sm" variant="outline" disabled={busy || t.keywords.length === 0 || p.suggestingKey === t.key}
                    onClick={() => on.suggest(t.key)}>
                    {p.suggestingKey === t.key ? "Cerco…" : "Suggerisci parole"}
                  </Button>
                </div>

                {sugg.length > 0 && (
                  <ul className="flex flex-wrap gap-1.5" aria-label={`Parole suggerite per il tema ${i + 1}`}>
                    {sugg.map((s) => (
                      <li key={s.term}>
                        <button type="button" aria-label={`Aggiungi la parola ${s.term}`} onClick={() => on.pickSuggestion(t.key, s.term)}
                          className="rounded-full border border-dashed border-border bg-background px-2.5 py-0.5 text-xs hover:bg-accent">
                          + {s.term} · {formatInt(s.count)} mention
                        </button>
                      </li>
                    ))}
                  </ul>
                )}

                <div id={errId} role={mine.length > 0 && p.showErrors !== false ? "alert" : undefined} className="text-sm text-neg">
                  {mine.map((e, j) => <p key={j}>{e.text}</p>)}
                </div>
              </section>
            );
          })}
          {p.suggestError && <p role="alert" className="text-sm text-neg">{p.suggestError}</p>}
          <Button type="button" size="sm" variant="outline" disabled={busy || themes.length >= LIMITS.maxThemes} data-add-theme onClick={on.addTheme}>
            Aggiungi tema
          </Button>
        </div>

        <section aria-label="Anteprima" className="space-y-2">
          <Button type="button" size="sm" variant="outline" disabled={p.previewing || busy} onClick={on.preview}>
            {p.previewing ? "Calcolo…" : "Anteprima copertura"}
          </Button>
          {p.previewError && <p role="alert" className="text-sm text-neg">{p.previewError}</p>}
          {p.preview && (
            <div className="space-y-2 text-sm">
              <p><strong>{coverageText(p.preview)}</strong></p>
              <ul className="space-y-0.5">
                {p.preview.themes.map((t) => (
                  <li key={t.id}>{t.name || "Senza nome"}: {formatInt(t.count)} mention ({formatInt(t.pct)}%)</li>
                ))}
              </ul>
              {p.preview.warnings.length > 0 && (
                <ul className="list-disc space-y-0.5 pl-5 text-muted-foreground">
                  {p.preview.warnings.map((w, i) => <li key={i}>{warningText(w.code, { keyword: w.keyword, share: w.share, variant: w.variant })}</li>)}
                </ul>
              )}
            </div>
          )}
        </section>

        {phase.kind === "applying" && <p role="status" className="text-sm text-muted-foreground">Applico i temi a tutte le mention…</p>}
        {phase.kind === "saving" && <p role="status" className="text-sm text-muted-foreground">Salvataggio…</p>}
        {phase.kind === "invalid" && <p role="alert" className="text-sm text-neg">{phase.message}: controlla i campi evidenziati.</p>}
        {phase.kind === "error" && <p role="alert" className="text-sm text-neg">{phase.message}</p>}
        {phase.kind === "timeout" && (
          <div role="status" className="flex flex-wrap items-center gap-2 text-sm">
            <span>I temi sono salvati, ma l'assegnazione alle mention sta durando più del previsto.</span>
            <Button type="button" size="sm" variant="outline" onClick={on.retry}>Riprova</Button>
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2">
          <Button type="button" disabled={!p.canSave || busy} aria-describedby="theme-save-hint" onClick={on.save}>Salva temi</Button>
          <Button type="button" variant="outline" onClick={on.cancel}>{p.confirmingCancel ? "Conferma di scartare" : "Annulla"}</Button>
          {p.confirmingCancel && <Button type="button" variant="outline" onClick={on.keepEditing}>Continua a modificare</Button>}
          {!p.canSave && (
            <span id="theme-save-hint" className="text-xs text-muted-foreground">
              Ogni tema ha bisogno di un nome e di almeno una parola chiave valida.
            </span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function ThemeEditor({ projectId, initial, onSaved, onCancel, autoDiscover = false }: {
  projectId: number; initial: Theme[] | null; onSaved: () => void; onCancel: () => void;
  /** opened from «Scopri temi dai dati»: run the discovery right away */
  autoDiscover?: boolean;
}) {
  const [themes, dispatch] = useReducer(editorReducer, initial, initialEditorThemes);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [serverErrors, setServerErrors] = useState<EditorError[]>([]);
  const [preview, setPreview] = useState<ThemePreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [phase, setPhase] = useState<SavePhase>({ kind: "idle" });
  const [suggestions, setSuggestions] = useState<Record<string, SuggestedKeyword[]>>({});
  const [freq, setFreq] = useState<SuggestedKeyword[] | null>(null);
  const [freqLoading, setFreqLoading] = useState(false);
  const [suggestingKey, setSuggestingKey] = useState<string | null>(null);
  const [suggestError, setSuggestError] = useState<string | null>(null);
  const [confirmingCancel, setConfirmingCancel] = useState(false);
  const [showErrors, setShowErrors] = useState(false);
  // the server order of the themes is kept as is (no sorting): what you open is what you saved
  const initialJson = useRef(JSON.stringify(toPayload(initialEditorThemes(initial))));
  const [activeKey, setActiveKey] = useState<string>(themes[0]?.key ?? "k0");

  const themesRef = useRef(themes);
  themesRef.current = themes;
  const draftsRef = useRef(drafts);
  draftsRef.current = drafts;
  const focusRef = useRef<string | null>(null);   // CSS selector to focus after the next render
  const ctrl = useRef<ReturnType<typeof createThemeSaveController> | null>(null);
  const onSavedRef = useRef(onSaved);
  onSavedRef.current = onSaved;

  useEffect(() => {
    const c = createThemeSaveController({
      save: () => saveManualThemes(projectId, toPayload(themesRef.current)),
      status: () => getThemesStatus(projectId),
      sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
      onChange: setPhase,
      onSaved: () => onSavedRef.current(),
    });
    ctrl.current = c;
    return () => c.cancel();   // unmount: stop polling
  }, [projectId]);

  // opening the editor moves the focus to its title, so keyboard and screen reader users start from the top of it
  useEffect(() => { document.querySelector<HTMLElement>("[data-editor-title]")?.focus(); }, []);

  useEffect(() => {
    if (!focusRef.current) return;
    document.querySelector<HTMLElement>(focusRef.current)?.focus();
    focusRef.current = null;
  });

  // an edit makes the previous preview and the server errors stale
  const touch = useCallback(() => { setPreview(null); setServerErrors([]); setPhase((p) => (p.kind === "invalid" || p.kind === "error" ? { kind: "idle" } : p)); }, []);

  const commitDraft = (key: string) => {
    const text = draftsRef.current[key];
    if (!text || !text.trim()) return;
    dispatch({ type: "add_keywords", key, text });
    setDrafts((d) => ({ ...d, [key]: "" }));
    touch();
  };

  const check = validateEditor(themes);
  const clientErrors = check.errors.filter((e) => {
    if (e.key === "") return themes.length > 0;
    const t = themes.find((x) => x.key === e.key);
    return !!t && (t.name.trim() !== "" || t.keywords.length > 0); // a blank new theme is not an error yet
  });
  const serverMapped = serverErrors;
  const errors = [...serverMapped, ...clientErrors.filter((c) => !serverMapped.some((s) => s.key === c.key && s.text === c.text))];

  useEffect(() => {
    if (phase.kind === "invalid") setServerErrors(serverErrorsToEditor(phase.errors, themesRef.current));
  }, [phase]);

  // proposals from the data go into the editor as drafts: nothing is saved until «Salva temi»
  const addDiscovered = (list: ThemeDraft[]): string => {
    const plan = planMerge(themesRef.current, list);
    if (plan.add.length > 0) {
      const action = { type: "append" as const, themes: plan.add, replaceBlank: plan.replaceBlank };
      const next = editorReducer(themesRef.current, action);
      const before = new Set(plan.replaceBlank ? [] : themesRef.current.map((t) => t.key));
      const fresh = next.filter((t) => !before.has(t.key)).map((t) => t.key);
      dispatch(action);
      setDrafts((d) => { const n = { ...d }; for (const k of fresh) delete n[k]; return n; });
      setSuggestions((s) => { const n = { ...s }; for (const k of fresh) delete n[k]; return n; });
      if (fresh[0]) setActiveKey(fresh[0]);
      touch();
    }
    return mergeText(plan);
  };

  const addTo = (key: string, term: string) => { dispatch({ type: "add_keywords", key, text: term }); touch(); };

  const on: ViewProps["on"] = {
    rename: (key, name) => { dispatch({ type: "rename", key, name }); touch(); },
    draft: (key, text) => setDrafts((d) => ({ ...d, [key]: text })),
    addKeywords: commitDraft,
    removeKeyword: (key, keyword) => {
      dispatch({ type: "remove_keyword", key, keyword }); touch();
      focusRef.current = `[data-theme-kw="${key}"]`;
    },
    addTheme: () => {
      const next = `k${Math.max(-1, ...themes.map((t) => Number(t.key.slice(1)) || 0)) + 1}`;
      dispatch({ type: "add_theme" }); touch(); setActiveKey(next);
      focusRef.current = `[data-theme-name="${next}"]`;
    },
    removeTheme: (key) => {
      dispatch({ type: "remove_theme", key }); touch();
      setActiveKey((a) => (a === key ? themes.find((t) => t.key !== key)?.key ?? a : a));
      focusRef.current = "[data-add-theme]";
    },
    suggest: async (key) => {
      const t = themesRef.current.find((x) => x.key === key);
      if (!t || t.keywords.length === 0) return;
      setSuggestingKey(key); setSuggestError(null);
      try {
        const r = await suggestThemeKeywords(projectId, { seed: t.keywords, limit: 12 });
        setSuggestions((s) => ({ ...s, [key]: r.terms }));
      } catch (e) { setSuggestError(msg(e)); }
      finally { setSuggestingKey(null); }
    },
    pickSuggestion: (key, term) => addTo(key, term),
    loadFreq: async () => {
      setFreqLoading(true); setSuggestError(null);
      try { setFreq((await suggestThemeKeywords(projectId, { limit: 30 })).terms); }
      catch (e) { setSuggestError(msg(e)); }
      finally { setFreqLoading(false); }
    },
    pickFreq: (term) => addTo(themesRef.current.some((t) => t.key === activeKey) ? activeKey : themesRef.current[0].key, term),
    preview: async () => {
      setPreviewing(true); setPreviewError(null);
      try { setPreview(await previewManualThemes(projectId, toPayload(themesRef.current))); }
      catch (e) { setPreviewError(msg(e)); }
      finally { setPreviewing(false); }
    },
    save: () => { setShowErrors(true); void ctrl.current?.save(); },
    retry: () => { void ctrl.current?.retry(); },
    cancel: () => {
      const dirty = JSON.stringify(toPayload(themesRef.current)) !== initialJson.current || Object.values(draftsRef.current).some((d) => d.trim() !== "");
      if (dirty && !confirmingCancel) { setConfirmingCancel(true); return; }
      onCancel();
    },
    keepEditing: () => setConfirmingCancel(false),
    blurTheme: () => setShowErrors(true),
    focusTheme: setActiveKey,
  };

  return (
    <ThemeEditorView
      themes={themes} errors={errors} preview={preview} previewing={previewing} previewError={previewError} phase={phase}
      drafts={drafts} suggestions={suggestions} freq={freq} suggestingKey={suggestingKey} freqLoading={freqLoading}
      suggestError={suggestError} activeKey={activeKey} canSave={check.ok} confirmingCancel={confirmingCancel} showErrors={showErrors} on={on}
      discovery={<ThemeDiscovery projectId={projectId} autoRun={autoDiscover} onAdd={addDiscovered} />}
    />
  );
}

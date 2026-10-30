import { useEffect, useReducer, useRef, useState } from "react";
import { discoverThemes, type DiscoveredThemes } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  coverageLabel, methodLabel, pickedCount, pickedDrafts, proposalsReducer, resultText, toProposals,
  type Proposal, type ProposalAction, type ProposalPart, type ThemeDraft,
} from "@/lib/discoverThemes";
import { LIMITS } from "@/lib/themeEditor";

export interface DiscoveryViewProps {
  loading: boolean;
  error: string | null;
  result: DiscoveredThemes | null;
  proposals: Proposal[];
  /** what the last «Aggiungi all'editor» did (announced by aria-live) */
  notice: string | null;
  on: { discover: () => void; act: (a: ProposalAction) => void; add: () => void; close: () => void };
}

function Entry({ part, path, label, exact, act }: {
  part: ProposalPart; path: { i: number; sub?: number }; label: string; exact: boolean; act: (a: ProposalAction) => void;
}) {
  const id = `disc-${path.i}${path.sub != null ? `-${path.sub}` : ""}`;
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <input id={id} type="checkbox" className="h-4 w-4" checked={part.picked}
          aria-label={`Scegli ${label} ${part.name || "senza nome"}`} onChange={() => act({ type: "toggle", ...path })} />
        <Input aria-label={`Nome di ${label} ${part.name || "senza nome"}`} className="h-8 w-56" value={part.name}
          maxLength={LIMITS.nameMax + 20} onChange={(e) => act({ type: "rename", name: e.target.value, ...path })} />
        <span className="text-xs text-muted-foreground">{coverageLabel(part.coverage, exact)}</span>
      </div>
      {part.keywords.length > 0 ? (
        <ul className="flex flex-wrap gap-1.5 pl-6" aria-label={`Parole chiave di ${label} ${part.name || "senza nome"}`}>
          {part.keywords.map((k) => (
            <li key={k}>
              <button type="button" aria-label={`Togli la parola ${k} da ${label} ${part.name || "senza nome"}`} onClick={() => act({ type: "remove_keyword", keyword: k, ...path })}
                className="rounded-full border border-border bg-background px-2.5 py-0.5 text-xs hover:bg-accent">{k} ×</button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="pl-6 text-xs text-neg">Nessuna parola chiave: questa proposta non verrà aggiunta.</p>
      )}
    </div>
  );
}

/** Presentational part (props only): rendered statically in the tests. */
export function ThemeDiscoveryView(p: DiscoveryViewProps) {
  const { result, proposals, on } = p;
  const exact = result?.exact ?? true;
  const picked = pickedCount(proposals);
  return (
    <section aria-label="Scopri temi dai dati" className="space-y-3 rounded-lg border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-medium">Proposte dai dati</h3>
        {/* aria-disabled, not disabled: a disabled button drops the keyboard focus to the page (the container ignores repeat clicks) */}
        <Button type="button" size="sm" variant="outline" aria-disabled={p.loading || undefined} onClick={() => { if (!p.loading) on.discover(); }}
          className={p.loading ? "cursor-wait opacity-60" : undefined} data-discover-btn="">
          {p.loading ? "Analizzo i testi…" : result ? "Scopri di nuovo" : "Scopri temi dai dati"}
        </Button>
        {result && <Button type="button" size="sm" variant="ghost" onClick={on.close}>Chiudi le proposte</Button>}
      </div>
      {!result && !p.loading && (
        <p className="text-xs text-muted-foreground">Gratis: raggruppa le parole che compaiono spesso insieme nelle mention. Nulla viene salvato finché non premi «Salva temi».</p>
      )}
      <div aria-live="polite" className="space-y-1 text-sm">
        {p.loading && <p className="text-muted-foreground">Analizzo i testi del progetto: può servire qualche secondo.</p>}
        {result && !p.loading && <p>{resultText(result)}</p>}
        {p.notice && <p className="text-muted-foreground">{p.notice}</p>}
      </div>
      {p.error && <p role="alert" className="text-sm text-neg">Non riesco a proporre temi: {p.error}</p>}
      {result && !p.loading && proposals.length > 0 && (
        <>
          <p className="text-xs text-muted-foreground">{methodLabel(result)}</p>
          <ul className="space-y-3">
            {proposals.map((t, i) => (
              <li key={i} className="space-y-2 rounded-md border border-border p-2">
                <Entry part={t} path={{ i }} label="il tema" exact={exact} act={on.act} />
                {t.subthemes.length > 0 && (
                  <div className="space-y-2 border-l border-border pl-4">
                    <p className="text-xs text-muted-foreground">Sottotemi (si aggiungono come temi a sé, se li spunti):</p>
                    <ul className="space-y-2" aria-label={`Sottotemi di ${t.name || "senza nome"}`}>
                      {t.subthemes.map((s, j) => (
                        <li key={j}><Entry part={s} path={{ i, sub: j }} label="il sottotema" exact={exact} act={on.act} /></li>
                      ))}
                    </ul>
                  </div>
                )}
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" size="sm" disabled={picked === 0} onClick={on.add}>Aggiungi all&apos;editor</Button>
            <span className="text-xs text-muted-foreground">
              {picked === 0 ? "Spunta almeno una proposta." : `${picked} selezionat${picked === 1 ? "a" : "e"} · non salva: dopo premi «Salva temi».`}
            </span>
          </div>
        </>
      )}
    </section>
  );
}

const msg = (e: unknown) => (e instanceof Error ? e.message : "operazione non riuscita");

/** Container: calls the free discovery endpoint and hands the ticked drafts to the editor (`onAdd` returns the text to announce). */
export function ThemeDiscovery({ projectId, autoRun = false, onAdd }: {
  projectId: number; autoRun?: boolean; onAdd: (drafts: ThemeDraft[]) => string;
}) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DiscoveredThemes | null>(null);
  const [proposals, act] = useReducer(
    (s: Proposal[], a: ProposalAction | { type: "load"; list: Proposal[] }) => (a.type === "load" ? a.list : proposalsReducer(s, a)),
    [],
  );
  const [notice, setNotice] = useState<string | null>(null);
  const busy = useRef(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const discover = async () => {
    if (busy.current) return;
    busy.current = true;
    setLoading(true); setError(null); setNotice(null);
    try {
      const res = await discoverThemes(projectId);
      if (!alive.current) return;
      setResult(res);
      act({ type: "load", list: toProposals(res) });
    } catch (e) { if (alive.current) setError(msg(e)); }
    finally { busy.current = false; if (alive.current) setLoading(false); }
  };

  const ran = useRef(false);
  useEffect(() => {
    if (autoRun && !ran.current) { ran.current = true; void discover(); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoRun]);

  // «Aggiungi all'editor» and «Chiudi le proposte» remove the list (and the focused button): the focus goes back to «Scopri»
  const refocus = useRef(false);
  useEffect(() => {
    if (!refocus.current) return;
    refocus.current = false;
    document.querySelector<HTMLElement>("[data-discover-btn]")?.focus();
  });
  const add = () => {
    setNotice(onAdd(pickedDrafts(proposals)));
    setResult(null);
    act({ type: "load", list: [] });
    refocus.current = true;
  };

  return (
    <ThemeDiscoveryView loading={loading} error={error} result={result} proposals={proposals} notice={notice}
      on={{ discover, act, add, close: () => { setResult(null); act({ type: "load", list: [] }); refocus.current = true; } }} />
  );
}

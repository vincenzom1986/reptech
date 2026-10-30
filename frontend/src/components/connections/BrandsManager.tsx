import { useEffect, useRef, useState } from "react";
import { discoverBrands, getIndexConfig, suggestBrands, updateIndexConfig, type BrandSuggestion, type DiscoveredBrands, type IndexConfigData } from "@/api";
import { Button } from "@/components/ui/button";
import { AiAction } from "@/components/ai/AiAction";
import { Input } from "@/components/ui/input";
import {
  MAX_BRANDS, buildSavePayload, discoveredMergeText, dropBlankRows, mergeBrands, mergeDiscovered, newRowId, toBrands, toRows,
  validateBrands, type BrandRow,
} from "@/lib/brands";
import { BrandDiscoveryList } from "./BrandDiscoveryList";

type Row = BrandRow;
const msg = (e: unknown) => (e instanceof Error ? e.message : "Operazione non riuscita");

/** Tracked brands editor (admin/owner only: the caller gates it). The AI is only called after an explicit confirmation. */
export function BrandsManager({ projectId, onChanged }: { projectId: number; onChanged?: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestions, setSuggestions] = useState<BrandSuggestion[] | null>(null);
  const [checked, setChecked] = useState(0);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const [discovering, setDiscovering] = useState(false);
  const [found, setFound] = useState<DiscoveredBrands | null>(null);
  const [foundPicked, setFoundPicked] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const busy = useRef(false); // synchronous in-flight guard: state updates land only after re-render
  // «Aggiungi» / «Chiudi le proposte» remove the proposals (and the focused button): the focus goes back to «Suggerisci dai dati»
  const refocus = useRef(false);
  useEffect(() => {
    if (!refocus.current) return;
    refocus.current = false;
    document.querySelector<HTMLElement>("[data-brand-discover]")?.focus();
  });

  useEffect(() => {
    let alive = true;
    getIndexConfig(projectId)
      .then((c) => { if (!alive) return; setConfig(c); setRows(toRows(c.tracked_brands ?? [])); })
      .catch((e) => { if (alive) setLoadError(msg(e)); });
    return () => { alive = false; };
  }, [projectId]);

  const edit = (i: number, patch: Partial<Row>) => { setSaved(false); setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r))); };

  const runSuggest = async () => {
    if (busy.current) return;
    busy.current = true;
    setSuggesting(true); setError(null); setNotice(null); setSuggestions(null);
    try {
      const res = await suggestBrands(projectId);
      setSuggestions(res.suggestions); setChecked(res.checked); setPicked(new Set());
    } catch (e) { setError(msg(e)); }
    finally { busy.current = false; setSuggesting(false); }
  };

  // free, no AI, no cost confirmation: statistical proposals from the project texts
  const runDiscover = async () => {
    if (busy.current) return;
    busy.current = true;
    setDiscovering(true); setError(null); setNotice(null); setFound(null);
    try {
      const res = await discoverBrands(projectId);
      setFound(res); setFoundPicked(new Set());
      setNotice(res.brands.length > 0
        ? `Trovati ${res.brands.length} brand nei dati: spunta quelli da aggiungere.`
        : "Nessun brand ricorrente trovato nei dati.");
    } catch (e) { setError(`Non riesco a cercare i brand nei dati: ${msg(e)}`); }
    finally { busy.current = false; setDiscovering(false); }
  };

  const addFound = () => {
    if (!found) return;
    const chosen = found.brands.filter((_, i) => foundPicked.has(i)).map((b) => ({ name: b.name, keywords: [...b.keywords] }));
    const kept = dropBlankRows(rows);
    const m = mergeDiscovered(toBrands(kept), chosen);
    // rows already in the editor keep their id (and their exact text); only the new brands get new rows
    const added = toRows(m.brands.slice(kept.length));
    setRows([...kept, ...added]); setSaved(false);
    setNotice(discoveredMergeText(m));
    setFound(null); setFoundPicked(new Set());
    refocus.current = true;
  };

  const addPicked = () => {
    if (!suggestions) return;
    const chosen = suggestions.filter((_, i) => picked.has(i)).map((s) => ({ name: s.name, keywords: [...s.keywords] }));
    const { brands, dropped } = mergeBrands(toBrands(rows), chosen);
    setRows(toRows(brands)); setSaved(false);
    setNotice(dropped > 0 ? `Oltre il limite di ${MAX_BRANDS} brand: ${dropped} proposte non aggiunte` : null);
    setSuggestions(null); setPicked(new Set());
  };

  const save = async () => {
    if (busy.current || !config) return;
    busy.current = true;
    try {
      setError(null); setNotice(null); setSaved(false);
      const kept = dropBlankRows(rows);
      const invalid = validateBrands(toBrands(kept));
      if (invalid) { setError(invalid); return; }
      setSaving(true);
      // re-read right before the PUT: the whole config is written back, so a change made elsewhere meanwhile must not be lost
      const fresh = await getIndexConfig(projectId);
      const next = await updateIndexConfig(projectId, buildSavePayload(fresh, kept));
      setConfig(next); setRows(toRows(next.tracked_brands ?? [])); setSaved(true); onChanged?.();
    } catch (e) { setError(msg(e)); }
    finally { busy.current = false; setSaving(false); }
  };

  if (loadError) return <p role="alert" className="text-sm text-neg">Impossibile caricare i brand: {loadError}</p>;
  if (!config) return <p className="text-sm text-muted-foreground">Caricamento…</p>;

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Un brand è un nome con le parole chiave che lo identificano (separate da virgola). Servono per filtrare e confrontare i brand nelle analisi. Massimo {MAX_BRANDS} brand, 20 parole chiave ciascuno.
      </p>

      <div className="space-y-2">
        {rows.length === 0 && <p className="text-sm text-muted-foreground">Nessun brand: aggiungilo a mano o fatti proporre dai dati o dall'AI.</p>}
        {rows.map((r, i) => (
          <div key={r.id} className="flex flex-wrap items-center gap-2">
            <Input aria-label={`Nome brand ${i + 1}`} className="w-40" placeholder="Nome" value={r.name} onChange={(e) => edit(i, { name: e.target.value })} />
            <Input aria-label={`Parole chiave brand ${i + 1}`} className="min-w-[12rem] flex-1" placeholder="parola1, parola2" value={r.kw} onChange={(e) => edit(i, { kw: e.target.value })} />
            <Button type="button" size="sm" variant="outline" aria-label={r.name.trim() ? `Rimuovi ${r.name.trim()}` : `Rimuovi il brand ${i + 1}`} onClick={() => { setSaved(false); setRows((rs) => rs.filter((x) => x.id !== r.id)); }}>Rimuovi</Button>
          </div>
        ))}
        <Button type="button" size="sm" variant="outline" disabled={rows.length >= MAX_BRANDS} onClick={() => { setSaved(false); setRows((rs) => [...rs, { id: newRowId(), name: "", kw: "" }]); }}>Aggiungi brand</Button>
      </div>

      <section aria-label="Suggerimenti" className="space-y-2 rounded-lg border border-border p-3">
        <div className="flex flex-wrap items-start gap-2">
          {/* aria-disabled while searching: a disabled button drops the keyboard focus to the page */}
          <Button type="button" size="sm" variant="outline" aria-disabled={discovering || suggesting || undefined}
            className={discovering ? "cursor-wait opacity-60" : undefined} data-brand-discover="" onClick={() => { if (!discovering && !suggesting) void runDiscover(); }}>
            {discovering ? "Cerco nei dati…" : "Suggerisci dai dati"}
          </Button>
          <AiAction feature="brand_suggest" projectId={projectId} params={{}} variant="outline" disabled={suggesting || discovering} onRun={runSuggest}
            note="Verrà fatta una chiamata a un modello AI a pagamento su circa 300 post."
            label={suggesting ? "Analisi in corso…" : "Suggerisci con AI"} />
        </div>
        <p className="text-xs text-muted-foreground">«Suggerisci dai dati» è gratis: cerca i nomi scritti con l&apos;iniziale maiuscola che ricorrono su più canali.</p>
        {found && (
          <BrandDiscoveryList result={found} picked={foundPicked}
            onToggle={(i, on) => setFoundPicked((p) => { const n = new Set(p); if (on) n.add(i); else n.delete(i); return n; })}
            onAdd={addFound} onClose={() => { setFound(null); setFoundPicked(new Set()); refocus.current = true; }} />
        )}
        {suggestions && suggestions.length === 0 && <p className="text-sm text-muted-foreground">Nessun brand proposto.</p>}
        {suggestions && suggestions.length > 0 && (
          <div className="space-y-2">
            {suggestions.map((s, i) => (
              <label key={i} className="flex items-start gap-2 text-sm">
                <input type="checkbox" className="mt-1" checked={picked.has(i)} onChange={(e) => setPicked((p) => { const n = new Set(p); if (e.target.checked) n.add(i); else n.delete(i); return n; })} />
                <span>
                  <span className="font-medium">{s.name}</span> · {s.keywords.join(", ")}
                  <span className="block text-xs text-muted-foreground">trovato in {s.sample_mentions} testi su {checked} controllati</span>
                </span>
              </label>
            ))}
            <Button type="button" size="sm" disabled={picked.size === 0} onClick={addPicked}>Aggiungi selezionati</Button>
          </div>
        )}
      </section>

      <div aria-live="polite">{notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}</div>
      {error && <p role="alert" className="text-sm text-neg">{error}</p>}
      {saved && <p role="status" className="text-sm text-pos">Salvato. I conteggi si aggiornano in pochi minuti.</p>}
      <Button type="button" disabled={saving} onClick={save}>{saving ? "Salvataggio…" : "Salva"}</Button>
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import { getIndexConfig, suggestBrands, updateIndexConfig, type BrandSuggestion, type IndexConfigData } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { MAX_BRANDS, buildSavePayload, dropBlankRows, mergeBrands, newRowId, toBrands, toRows, validateBrands, type BrandRow } from "@/lib/brands";

type Row = BrandRow;
const msg = (e: unknown) => (e instanceof Error ? e.message : "Operazione non riuscita");

/** Tracked brands editor (admin/owner only: the caller gates it). The AI is only called after an explicit confirmation. */
export function BrandsManager({ projectId, onChanged }: { projectId: number; onChanged?: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [suggesting, setSuggesting] = useState(false);
  const [suggestions, setSuggestions] = useState<BrandSuggestion[] | null>(null);
  const [checked, setChecked] = useState(0);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const busy = useRef(false); // synchronous in-flight guard: state updates land only after re-render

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
    setConfirming(false); setSuggesting(true); setError(null); setNotice(null); setSuggestions(null);
    try {
      const res = await suggestBrands(projectId);
      setSuggestions(res.suggestions); setChecked(res.checked); setPicked(new Set());
    } catch (e) { setError(msg(e)); }
    finally { busy.current = false; setSuggesting(false); }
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
        {rows.length === 0 && <p className="text-sm text-muted-foreground">Nessun brand: aggiungilo a mano o fatti proporre dall'AI.</p>}
        {rows.map((r, i) => (
          <div key={r.id} className="flex flex-wrap items-center gap-2">
            <Input aria-label={`Nome brand ${i + 1}`} className="w-40" placeholder="Nome" value={r.name} onChange={(e) => edit(i, { name: e.target.value })} />
            <Input aria-label={`Parole chiave brand ${i + 1}`} className="min-w-[12rem] flex-1" placeholder="parola1, parola2" value={r.kw} onChange={(e) => edit(i, { kw: e.target.value })} />
            <Button type="button" size="sm" variant="outline" aria-label={r.name.trim() ? `Rimuovi ${r.name.trim()}` : `Rimuovi il brand ${i + 1}`} onClick={() => { setSaved(false); setRows((rs) => rs.filter((x) => x.id !== r.id)); }}>Rimuovi</Button>
          </div>
        ))}
        <Button type="button" size="sm" variant="outline" disabled={rows.length >= MAX_BRANDS} onClick={() => { setSaved(false); setRows((rs) => [...rs, { id: newRowId(), name: "", kw: "" }]); }}>Aggiungi brand</Button>
      </div>

      <section aria-label="Suggerimenti AI" className="space-y-2 rounded-lg border border-border p-3">
        <Button type="button" size="sm" variant="outline" disabled={suggesting || confirming} onClick={() => { setConfirming(true); setError(null); }}>
          {suggesting ? "Analisi in corso…" : "Suggerisci con AI"}
        </Button>
        {confirming && (
          <div role="group" aria-label="Conferma della chiamata AI" className="space-y-2 rounded-md bg-muted p-3 text-sm">
            <p>Verrà fatta una chiamata a un modello AI a pagamento su circa 300 post. Continuare?</p>
            <div className="flex gap-2">
              <Button type="button" size="sm" onClick={runSuggest}>Continua</Button>
              <Button type="button" size="sm" variant="outline" onClick={() => setConfirming(false)}>Annulla</Button>
            </div>
          </div>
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

      {notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}
      {error && <p role="alert" className="text-sm text-neg">{error}</p>}
      {saved && <p role="status" className="text-sm text-pos">Salvato. I conteggi si aggiornano in pochi minuti.</p>}
      <Button type="button" disabled={saving} onClick={save}>{saving ? "Salvataggio…" : "Salva"}</Button>
    </div>
  );
}

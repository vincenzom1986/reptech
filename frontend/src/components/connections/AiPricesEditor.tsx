import { useCallback, useEffect, useState } from "react";
import { AiPrice, deleteAiPrice, listAiPrices, setAiPrice } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatInputNumber, parseEuroInput, priceProblem } from "@/lib/aiEstimate";

export type PriceDrafts = Record<string, { input?: string; output?: string }>;
const fmt = (n: number | null) => (n === null ? "" : formatInputNumber(n));

/** Pure view of the price table (testable without a browser). */
export function AiPricesView({ prices, canEdit, drafts, onDraft, onSave, onRemove, busy, newModel, onNewModel, error }: {
  prices: AiPrice[]; canEdit: boolean; drafts: PriceDrafts;
  onDraft: (model: string, field: "input" | "output", v: string) => void;
  onSave: (model: string) => void; onRemove: (model: string) => void;
  busy: string | null; newModel: string; onNewModel: (v: string) => void; error?: string | null;
}) {
  return (
    <section aria-label="Prezzi dei modelli" className="space-y-3 rounded-lg border border-border p-4">
      <h5 className="text-sm font-semibold">Prezzi dei modelli</h5>
      <p className="text-xs text-muted-foreground">
        Prezzi in € per milione di token, inseriti dal proprietario: l'app non ne conosce nessuno. Senza prezzo le stime mostrano solo i token («costo non stimabile»).
      </p>
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted-foreground">
          <tr><th className="py-1 font-medium">Modello</th><th className="font-medium">Ingresso (€/Mtok)</th><th className="font-medium">Uscita (€/Mtok)</th><th /></tr>
        </thead>
        <tbody className="divide-y divide-border">
          {prices.map((p) => {
            const d = drafts[p.model] ?? {};
            const has = p.input_eur_per_mtok !== null;
            return (
              <tr key={p.model}>
                <td className="py-1.5 pr-2 break-all">{p.model}{!has && <span className="block text-xs text-muted-foreground">Prezzo mancante</span>}</td>
                {canEdit ? (
                  <>
                    <td className="pr-2"><Input inputMode="decimal" className="h-8 w-24" aria-label={`Prezzo in ingresso, € per milione di token, ${p.model}`} value={d.input ?? fmt(p.input_eur_per_mtok)} onChange={(e) => onDraft(p.model, "input", e.target.value)} /></td>
                    <td className="pr-2"><Input inputMode="decimal" className="h-8 w-24" aria-label={`Prezzo in uscita, € per milione di token, ${p.model}`} value={d.output ?? fmt(p.output_eur_per_mtok)} onChange={(e) => onDraft(p.model, "output", e.target.value)} /></td>
                    <td className="whitespace-nowrap text-right">
                      <Button type="button" size="sm" variant="outline" className="h-8" disabled={busy === p.model} onClick={() => onSave(p.model)}>Salva</Button>
                      {has && <Button type="button" size="sm" variant="ghost" className="h-8" disabled={busy === p.model} aria-label={`Rimuovi il prezzo di ${p.model}`} onClick={() => onRemove(p.model)}>Rimuovi</Button>}
                    </td>
                  </>
                ) : (
                  <>
                    <td className="tabular-nums">{has ? fmt(p.input_eur_per_mtok) : "—"}</td>
                    <td className="tabular-nums">{has ? fmt(p.output_eur_per_mtok) : "—"}</td>
                    <td />
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
      {canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Input className="h-8 w-72" aria-label="Aggiungi un modello" placeholder="Aggiungi un modello (es. openai/gpt-4o)" value={newModel} onChange={(e) => onNewModel(e.target.value)} />
          <span className="text-xs text-muted-foreground">poi compila i due prezzi nella nuova riga</span>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-neg">{error}</p>}
    </section>
  );
}

/** Price table: the admin reads it, the owner edits it. */
export function AiPricesEditor({ canEdit, onChanged }: { canEdit: boolean; onChanged?: () => void }) {
  const [prices, setPrices] = useState<AiPrice[] | null>(null);
  const [drafts, setDrafts] = useState<PriceDrafts>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [newModel, setNewModel] = useState("");
  const load = useCallback(() => {
    listAiPrices().then((p) => { setPrices(p); setDrafts({}); setError(null); }).catch(() => setError("Impossibile caricare i prezzi. Riprova."));
  }, []);
  useEffect(load, [load]);

  // typing a new model id adds a blank row for it (saved only when its prices are filled in)
  const rows = prices === null ? [] : (() => {
    const id = newModel.trim();
    return id && !prices.some((p) => p.model === id) ? [...prices, { model: id, input_eur_per_mtok: null, output_eur_per_mtok: null, updated_at: null }] : prices;
  })();

  async function save(model: string) {
    const cur = rows.find((p) => p.model === model);
    const d = drafts[model] ?? {};
    const rawIn = d.input ?? fmt(cur?.input_eur_per_mtok ?? null), rawOut = d.output ?? fmt(cur?.output_eur_per_mtok ?? null);
    const problem = priceProblem(rawIn) ?? priceProblem(rawOut);
    if (problem) { setError(problem); return; }
    const inp = parseEuroInput(rawIn) as number, out = parseEuroInput(rawOut) as number;
    setBusy(model); setError(null);
    try { await setAiPrice(model, inp, out); if (model === newModel.trim()) setNewModel(""); load(); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : "Salvataggio non riuscito"); }
    finally { setBusy(null); }
  }
  async function remove(model: string) {
    setBusy(model); setError(null);
    try { await deleteAiPrice(model); load(); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : "Rimozione non riuscita"); }
    finally { setBusy(null); }
  }

  if (prices === null) return error ? <p role="alert" className="text-sm text-neg">{error}</p> : <p className="text-sm text-muted-foreground">Caricamento dei prezzi…</p>;
  return (
    <AiPricesView prices={rows} canEdit={canEdit} drafts={drafts} busy={busy} error={error} newModel={newModel} onNewModel={setNewModel}
      onDraft={(m, f, v) => setDrafts((d) => ({ ...d, [m]: { ...d[m], [f]: v } }))} onSave={save} onRemove={remove} />
  );
}

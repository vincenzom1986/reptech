import { useCallback, useEffect, useState } from "react";
import { AiPrice, deleteAiPrice, listAiPrices, setAiPrice } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatInputNumber, parseEuroInput, priceProblem } from "@/lib/aiEstimate";
import { PriceDrafts, draftsToSave, listPriceText, loadRate, parseRate, prefillDrafts, prefillableRows, storeRate } from "@/lib/aiPrices";

export type { PriceDrafts } from "@/lib/aiPrices";
const fmt = (n: number | null) => (n === null ? "" : formatInputNumber(n));

export const PRICES_SECTION_ID = "ai-prices";

/** Pure view of the price table (testable without a browser). */
export function AiPricesView({ prices, canEdit, drafts, onDraft, onSave, onRemove, busy, newModel, onNewModel, error, rate = "", onRate, onPrefill, onSaveAll }: {
  prices: AiPrice[]; canEdit: boolean; drafts: PriceDrafts;
  onDraft: (model: string, field: "input" | "output", v: string) => void;
  onSave: (model: string) => void; onRemove: (model: string) => void;
  busy: string | null; newModel: string; onNewModel: (v: string) => void; error?: string | null;
  rate?: string; onRate?: (v: string) => void; onPrefill?: () => void; onSaveAll?: () => void;
}) {
  const rateOk = parseRate(rate) !== null;
  const nPrefill = prefillableRows(prices).length;
  const nToSave = draftsToSave(prices, drafts).length;
  return (
    <section id={PRICES_SECTION_ID} tabIndex={-1} aria-labelledby="ai-prices-title" className="space-y-3 rounded-lg border border-border p-4 focus:outline-none focus-visible:ring-2 focus-visible:ring-ring">
      <h5 id="ai-prices-title" className="text-sm font-semibold">Prezzi dei modelli</h5>
      <p className="text-xs text-muted-foreground">
        Prezzi in € per milione di token, inseriti dal proprietario: sono gli unici usati per stime e consumi. Senza prezzo le stime mostrano solo i token («costo non stimabile»).
      </p>
      <p className="text-xs text-muted-foreground">
        Il listino in dollari viene dal catalogo incluso nell'app ed è solo indicativo: verifica sul sito del servizio prima di usarlo.
      </p>
      {prices.some((p) => p.list_pending) && (
        <p role="status" className="text-xs text-muted-foreground">Sto caricando il listino: ci vogliono pochi secondi dopo un riavvio.</p>
      )}
      {canEdit && nPrefill > 0 && (
        <div className="flex flex-wrap items-end gap-2 rounded-md bg-muted/50 p-3">
          <label className="text-sm">
            <span className="block text-xs text-muted-foreground">Cambio: 1 USD = … €</span>
            <Input inputMode="decimal" className="h-8 w-24" aria-label="Cambio: quanti euro vale 1 dollaro (es. 0,92)" placeholder="es. 0,92" value={rate} onChange={(e) => onRate?.(e.target.value)} />
          </label>
          <Button type="button" size="sm" variant="outline" className="h-8" disabled={!rateOk || busy !== null} onClick={onPrefill}>
            Precompila in € dal listino
          </Button>
          <span className="text-xs text-muted-foreground">
            {rateOk ? `Riempie ${nPrefill === 1 ? "la bozza dell'unico modello" : `le bozze dei ${nPrefill} modelli`} senza prezzo e con listino: niente viene salvato finché non premi Salva.` : "Inserisci il cambio per precompilare."}
          </span>
        </div>
      )}
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-muted-foreground">
          <tr>
            <th className="py-1 font-medium">Modello</th>
            <th className="font-medium">Listino (USD/Mtok)<span className="block font-normal">ingresso / uscita</span></th>
            <th className="font-medium">Ingresso (€/Mtok)</th><th className="font-medium">Uscita (€/Mtok)</th><th />
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {prices.map((p) => {
            const d = drafts[p.model] ?? {};
            const has = p.input_eur_per_mtok !== null;
            return (
              <tr key={p.model}>
                <td className="py-1.5 pr-2 break-all">{p.model}{!has && <span className="block text-xs text-muted-foreground">Prezzo mancante</span>}</td>
                <td className="pr-2 tabular-nums text-muted-foreground">{listPriceText(p)}</td>
                {canEdit ? (
                  <>
                    <td className="pr-2"><Input inputMode="decimal" className="h-8 w-24" aria-label={`Prezzo in ingresso, € per milione di token, ${p.model}`} value={d.input ?? fmt(p.input_eur_per_mtok)} onChange={(e) => onDraft(p.model, "input", e.target.value)} /></td>
                    <td className="pr-2"><Input inputMode="decimal" className="h-8 w-24" aria-label={`Prezzo in uscita, € per milione di token, ${p.model}`} value={d.output ?? fmt(p.output_eur_per_mtok)} onChange={(e) => onDraft(p.model, "output", e.target.value)} /></td>
                    <td className="whitespace-nowrap text-right">
                      <Button type="button" size="sm" variant="outline" className="h-8" disabled={busy !== null} aria-label={`Salva il prezzo di ${p.model}`} onClick={() => onSave(p.model)}>Salva</Button>
                      {has && <Button type="button" size="sm" variant="ghost" className="h-8" disabled={busy !== null} aria-label={`Rimuovi il prezzo di ${p.model}`} onClick={() => onRemove(p.model)}>Rimuovi</Button>}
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
      {canEdit && nToSave > 0 && onSaveAll && (
        <Button type="button" size="sm" disabled={busy !== null} onClick={onSaveAll}>
          {busy === "*" ? "Salvo…" : `Salva i prezzi precompilati (${nToSave})`}
        </Button>
      )}
      {canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          <Input className="h-8 w-72" aria-label="Aggiungi un modello" placeholder="Aggiungi un modello (es. openai/gpt-4o)" value={newModel} onChange={(e) => onNewModel(e.target.value)} />
          <span className="text-xs text-muted-foreground">poi compila i due prezzi nella nuova riga</span>
        </div>
      )}
      {!canEdit && <p className="text-xs text-muted-foreground">I prezzi li inserisce il proprietario.</p>}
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
  const [rate, setRate] = useState(loadRate);
  const load = useCallback(() => {
    listAiPrices().then((p) => { setPrices(p); setDrafts({}); setError(null); }).catch(() => setError("Impossibile caricare i prezzi. Riprova."));
  }, []);
  useEffect(load, [load]);

  // the server loads the list-price catalog in the background (~20 s after a restart): ask again until it is ready
  const pending = prices?.some((x) => x.list_pending) ?? false;
  useEffect(() => {
    if (!pending) return;
    let tries = 0;
    const t = setInterval(() => {
      if (++tries > 8) { clearInterval(t); return; }
      listAiPrices().then((p) => { setPrices(p); if (!p.some((x) => x.list_pending)) clearInterval(t); }).catch(() => {});
    }, 4000);
    return () => clearInterval(t);
  }, [pending]);

  // typing a new model id adds a blank row for it (saved only when its prices are filled in)
  const rows: AiPrice[] = prices === null ? [] : (() => {
    const id = newModel.trim();
    return id && !prices.some((p) => p.model === id) ? [...prices, { model: id, input_eur_per_mtok: null, output_eur_per_mtok: null, updated_at: null, list_input_usd_per_mtok: null, list_output_usd_per_mtok: null }] : prices;
  })();

  async function save(model: string) {
    const cur = rows.find((p) => p.model === model);
    const d = drafts[model] ?? {};
    const rawIn = d.input ?? fmt(cur?.input_eur_per_mtok ?? null), rawOut = d.output ?? fmt(cur?.output_eur_per_mtok ?? null);
    const problem = priceProblem(rawIn) ?? priceProblem(rawOut);
    if (problem) { setError(`${model}: ${problem}`); return; }
    const inp = parseEuroInput(rawIn) as number, out = parseEuroInput(rawOut) as number;
    setBusy(model); setError(null);
    try { await setAiPrice(model, inp, out); if (model === newModel.trim()) setNewModel(""); load(); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : "Salvataggio non riuscito"); }
    finally { setBusy(null); }
  }
  async function saveAll() {
    const todo = draftsToSave(rows, drafts);
    setBusy("*"); setError(null);
    const failed: string[] = [];
    for (const t of todo) {
      try { await setAiPrice(t.model, t.input, t.output); } catch { failed.push(t.model); }
    }
    if (todo.some((t) => t.model === newModel.trim()) && !failed.includes(newModel.trim())) setNewModel("");
    setBusy(null);
    load(); onChanged?.();
    if (failed.length) setError(`Prezzi non salvati per: ${failed.join(", ")}. Riprova.`);
  }
  async function remove(model: string) {
    setBusy(model); setError(null);
    try { await deleteAiPrice(model); load(); onChanged?.(); }
    catch (e) { setError(e instanceof Error ? e.message : "Rimozione non riuscita"); }
    finally { setBusy(null); }
  }
  function prefill() {
    const r = parseRate(rate);
    if (r === null) return;
    storeRate(rate.trim());
    setDrafts((d) => prefillDrafts(rows, d, r));
  }

  if (prices === null) return error ? <p role="alert" className="text-sm text-neg">{error}</p> : <p className="text-sm text-muted-foreground">Caricamento dei prezzi…</p>;
  return (
    <AiPricesView prices={rows} canEdit={canEdit} drafts={drafts} busy={busy} error={error} newModel={newModel} onNewModel={setNewModel}
      rate={rate} onRate={setRate} onPrefill={prefill} onSaveAll={saveAll}
      onDraft={(m, f, v) => setDrafts((d) => ({ ...d, [m]: { ...d[m], [f]: v } }))} onSave={save} onRemove={remove} />
  );
}

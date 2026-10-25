import { useCallback, useEffect, useState } from "react";
import { AiUsageGroup, AiUsageSummary, getAiUsageSummary, setAiCap } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { euroInputProblem, featureLabel, formatEur, formatInputNumber, parseEuroInput } from "@/lib/aiEstimate";
import { publishAiStatus } from "@/lib/aiStatus";
import { formatInt } from "@/lib/formatNumber";

const costCell = (c: number | null) => (c === null ? "n/d" : formatEur(c));

function GroupTable({ title, nameHeader, rows, name }: { title: string; nameHeader: string; rows: AiUsageGroup[]; name: (r: AiUsageGroup) => string }) {
  if (rows.length === 0) return null;
  return (
    <table className="w-full text-sm">
      <caption className="pb-1 text-left text-xs font-medium text-muted-foreground">{title}</caption>
      <thead className="text-left text-xs text-muted-foreground">
        <tr><th className="py-1 font-medium">{nameHeader}</th><th className="text-right font-medium">Chiamate</th><th className="text-right font-medium">Token</th><th className="text-right font-medium">Costo</th></tr>
      </thead>
      <tbody className="divide-y divide-border">
        {rows.map((r) => (
          <tr key={name(r)}>
            <td className="py-1 break-all">{name(r)}</td>
            <td className="text-right tabular-nums">{formatInt(r.calls)}</td>
            <td className="text-right tabular-nums">{formatInt(r.tokens_in + r.tokens_out)}</td>
            <td className="text-right tabular-nums">{costCell(r.cost_eur)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Pure view of the «Consumi» section (testable without a browser). */
export function AiUsageView({ summary, canEdit, capDraft, onCapDraft, modeDraft, onModeDraft, onSaveCap, saving, capError }: {
  summary: AiUsageSummary; canEdit: boolean;
  capDraft: string; onCapDraft: (v: string) => void;
  modeDraft: "warn" | "block"; onModeDraft: (v: "warn" | "block") => void;
  onSaveCap: () => void; saving: boolean; capError?: string | null;
}) {
  const noCost = summary.unpriced_calls > 0 || summary.by_feature.some((r) => r.cost_eur === null) || summary.by_model.some((r) => r.cost_eur === null);
  return (
    <section aria-label="Consumi" className="space-y-3 rounded-lg border border-border p-4">
      <h5 className="text-sm font-semibold">Consumi</h5>
      {summary.calls === 0 ? (
        <p className="text-sm text-muted-foreground">Nessuna chiamata AI questo mese ({summary.month}).</p>
      ) : (
        <>
          <p className="text-sm">
            <span className="text-lg font-semibold tabular-nums">{formatEur(summary.total_eur)}</span>{" "}
            <span className="text-muted-foreground">nel mese {summary.month} · {formatInt(summary.calls)} chiamate · {formatInt(summary.tokens_in + summary.tokens_out)} token</span>
          </p>
          {summary.unpriced_calls > 0 && (
            <p className="text-xs text-muted-foreground">{formatInt(summary.unpriced_calls)} {summary.unpriced_calls === 1 ? "chiamata senza prezzo" : "chiamate senza prezzo"}: contate nei token, non nel totale in euro.</p>
          )}
          <GroupTable title="Per funzione" nameHeader="Funzione" rows={summary.by_feature} name={(r) => featureLabel(r.feature ?? "")} />
          <GroupTable title="Per modello" nameHeader="Modello" rows={summary.by_model} name={(r) => r.model ?? ""} />
          {summary.recent.length > 0 && (
            <table className="w-full text-xs">
              <caption className="pb-1 text-left text-xs font-medium text-muted-foreground">Ultime chiamate</caption>
              <thead className="text-left text-muted-foreground">
                <tr><th className="py-1 font-medium">Quando</th><th className="font-medium">Funzione</th><th className="font-medium">Modello</th><th className="text-right font-medium">Token</th><th className="text-right font-medium">Costo</th></tr>
              </thead>
              <tbody className="divide-y divide-border">
                {summary.recent.map((r, i) => (
                  <tr key={i}>
                    <td className="py-1">{r.created_at.slice(0, 16).replace("T", " ")}</td>
                    <td>{featureLabel(r.feature)}{r.status !== "ok" && <span className="text-neg"> · errore</span>}</td>
                    <td className="break-all">{r.model}</td>
                    <td className="text-right tabular-nums">{formatInt(r.tokens_in + r.tokens_out)}</td>
                    <td className="text-right tabular-nums">{costCell(r.cost_eur)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {noCost && <p className="text-xs text-muted-foreground">n/d = costo non stimabile (manca il prezzo del modello). Il proprietario può inserire i prezzi qui sotto.</p>}
        </>
      )}
      {canEdit ? (
        <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
          <label className="text-sm">
            <span className="block text-xs text-muted-foreground">Tetto mensile (€, vuoto = nessun tetto)</span>
            <Input inputMode="decimal" className="w-36" aria-label="Tetto mensile in euro (vuoto = nessun tetto)" placeholder="nessun tetto" value={capDraft} onChange={(e) => onCapDraft(e.target.value)} />
          </label>
          <label className="text-sm">
            <span className="block text-xs text-muted-foreground">Al superamento</span>
            <select aria-label="Cosa fare al superamento del tetto" className="h-9 rounded-md border border-input bg-background px-2 text-sm" value={modeDraft} onChange={(e) => onModeDraft(e.target.value as "warn" | "block")}>
              <option value="warn">Avvisa</option>
              <option value="block">Blocca</option>
            </select>
          </label>
          <Button type="button" size="sm" variant="outline" disabled={saving} onClick={onSaveCap}>{saving ? "Salvo…" : "Salva tetto"}</Button>
          {capError && <p role="alert" className="w-full text-sm text-neg">{capError}</p>}
        </div>
      ) : (
        <p className="border-t border-border pt-3 text-sm text-muted-foreground">
          {summary.cap_eur === null ? "Nessun tetto mensile." : `Tetto mensile: ${formatEur(summary.cap_eur)} (${summary.cap_mode === "block" ? "blocca" : "avvisa"}).`} Lo cambia il proprietario.
        </p>
      )}
      {canEdit && summary.cap_eur !== null && (
        <p className="text-xs text-muted-foreground">Tetto attuale: {formatEur(summary.cap_eur)} ({summary.cap_mode === "block" ? "blocca" : "avvisa"}). «Avvisa» mostra un avviso nella conferma; «Blocca» ferma le chiamate.</p>
      )}
    </section>
  );
}

/** «Consumi» under the AI switch: admin sees the month; the owner also edits the cap. */
export function AiUsagePanel({ canEdit, reloadKey = 0 }: { canEdit: boolean; reloadKey?: number }) {
  const [summary, setSummary] = useState<AiUsageSummary | null>(null);
  const [error, setError] = useState(false);
  const [capDraft, setCapDraft] = useState("");
  const [modeDraft, setModeDraft] = useState<"warn" | "block">("warn");
  const [saving, setSaving] = useState(false);
  const [capError, setCapError] = useState<string | null>(null);
  const load = useCallback(() => {
    getAiUsageSummary().then((s) => {
      setSummary(s); setError(false);
      setCapDraft(s.cap_eur === null ? "" : formatInputNumber(s.cap_eur));
      setModeDraft(s.cap_mode);
    }).catch(() => setError(true));
  }, []);
  useEffect(load, [load, reloadKey]);

  async function saveCap() {
    const cap = parseEuroInput(capDraft);
    if (cap === undefined) { setCapError(euroInputProblem(capDraft) ?? "Inserisci un importo in euro valido (es. 20 o 12,50), oppure lascia vuoto per nessun tetto."); return; }
    setSaving(true); setCapError(null);
    try { publishAiStatus(await setAiCap(cap, modeDraft)); load(); }
    catch (e) { setCapError(e instanceof Error ? e.message : "Salvataggio non riuscito"); }
    finally { setSaving(false); }
  }

  if (error) return <p role="alert" className="text-sm text-neg">Impossibile caricare i consumi. Riprova.</p>;
  if (!summary) return <p className="text-sm text-muted-foreground">Caricamento dei consumi…</p>;
  return <AiUsageView summary={summary} canEdit={canEdit} capDraft={capDraft} onCapDraft={setCapDraft} modeDraft={modeDraft} onModeDraft={setModeDraft} onSaveCap={saveCap} saving={saving} capError={capError} />;
}

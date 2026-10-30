import { useCallback, useEffect, useState } from "react";
import { AiUsageGroup, AiUsageSummary, getAiUsageSummary, setAiCap } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { euroInputProblem, featureLabel, formatEur, formatInputNumber, parseEuroInput } from "@/lib/aiEstimate";
import { publishAiStatus } from "@/lib/aiStatus";
import { formatDateTimeIt } from "@/lib/dateIt";
import { formatInt } from "@/lib/formatNumber";

const costCell = (c: number | null) => (c === null ? "n/d" : formatEur(c));
/** How many recent calls are shown before «Mostra tutte». */
export const RECENT_SHOWN = 5;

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
export function AiUsageView({ summary, showAll = false, onToggleAll, onGoToPrices, timeZone }: {
  summary: AiUsageSummary; showAll?: boolean; onToggleAll?: () => void; onGoToPrices?: () => void; timeZone?: string;
}) {
  const noCost = summary.unpriced_calls > 0 || summary.by_feature.some((r) => r.cost_eur === null) || summary.by_model.some((r) => r.cost_eur === null);
  const recent = showAll ? summary.recent : summary.recent.slice(0, RECENT_SHOWN);
  const more = summary.recent.length > RECENT_SHOWN;
  return (
    <section aria-label="Consumi" className="space-y-3 rounded-lg border border-border p-4">
      <h4 className="text-sm font-semibold">Consumi</h4>
      {summary.calls === 0 ? (
        <p className="text-sm text-muted-foreground">Nessuna chiamata AI questo mese ({summary.month}).</p>
      ) : (
        <>
          <p className="text-sm">
            <span className="text-lg font-semibold tabular-nums">{formatEur(summary.total_eur)}</span>{" "}
            <span className="text-muted-foreground">nel mese {summary.month} · {formatInt(summary.calls)} chiamate · {formatInt(summary.tokens_in + summary.tokens_out)} token</span>
          </p>
          {noCost && (
            <div className="flex flex-wrap items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              <span>
                {summary.unpriced_calls > 0
                  ? `${formatInt(summary.unpriced_calls)} ${summary.unpriced_calls === 1 ? "chiamata senza prezzo" : "chiamate senza prezzo"}: contate nei token, non nel totale in euro.`
                  : "Alcuni costi non sono stimabili: manca il prezzo del modello."}
                {" "}Inserisci il prezzo dei modelli per vedere il costo (n/d = costo non stimabile).
              </span>
              {onGoToPrices && <Button type="button" size="sm" variant="outline" className="h-7" onClick={onGoToPrices}>Vai ai prezzi dei modelli</Button>}
            </div>
          )}
          <GroupTable title="Per funzione" nameHeader="Funzione" rows={summary.by_feature} name={(r) => featureLabel(r.feature ?? "")} />
          <GroupTable title="Per modello" nameHeader="Modello" rows={summary.by_model} name={(r) => r.model ?? ""} />
          {summary.recent.length > 0 && (
            <div className="space-y-1">
              <table className="w-full text-xs">
                <caption className="pb-1 text-left text-xs font-medium text-muted-foreground">
                  Ultime chiamate{more && !showAll ? ` (${RECENT_SHOWN} di ${formatInt(summary.recent.length)})` : ""}
                </caption>
                <thead className="text-left text-muted-foreground">
                  <tr><th className="py-1 font-medium">Quando</th><th className="font-medium">Funzione</th><th className="font-medium">Modello</th><th className="text-right font-medium">Token</th><th className="text-right font-medium">Costo</th></tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {recent.map((r, i) => (
                    <tr key={i}>
                      <td className="py-1 whitespace-nowrap">{formatDateTimeIt(r.created_at, timeZone)}</td>
                      <td>{featureLabel(r.feature)}{r.status !== "ok" && <span className="text-neg"> · errore</span>}</td>
                      <td className="break-all">{r.model}</td>
                      <td className="text-right tabular-nums">{formatInt(r.tokens_in + r.tokens_out)}</td>
                      <td className="text-right tabular-nums">{costCell(r.cost_eur)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {more && onToggleAll && (
                <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs" aria-expanded={showAll} onClick={onToggleAll}>
                  {showAll ? "Mostra meno" : `Mostra tutte (${formatInt(summary.recent.length)})`}
                </Button>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

/** Pure view of the monthly cap: the owner edits it, the admin reads it. */
export function AiCapView({ summary, canEdit, capDraft, onCapDraft, modeDraft, onModeDraft, onSaveCap, saving, capError }: {
  summary: AiUsageSummary; canEdit: boolean;
  capDraft: string; onCapDraft: (v: string) => void;
  modeDraft: "warn" | "block"; onModeDraft: (v: "warn" | "block") => void;
  onSaveCap: () => void; saving: boolean; capError?: string | null;
}) {
  return (
    <section aria-label="Tetto mensile" className="space-y-3 rounded-lg border border-border p-4">
      <h4 className="text-sm font-semibold">Tetto mensile</h4>
      {canEdit ? (
        <>
          <div className="flex flex-wrap items-end gap-2">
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
          </div>
          {capError && <p role="alert" className="text-sm text-neg">{capError}</p>}
          <p className="text-xs text-muted-foreground">
            {summary.cap_eur !== null ? `Tetto attuale: ${formatEur(summary.cap_eur)} (${summary.cap_mode === "block" ? "blocca" : "avvisa"}). ` : "Nessun tetto impostato. "}
            «Avvisa» mostra un avviso nella conferma; «Blocca» ferma le chiamate.
          </p>
        </>
      ) : (
        <p className="text-sm text-muted-foreground">
          {summary.cap_eur === null ? "Nessun tetto mensile." : `Tetto mensile: ${formatEur(summary.cap_eur)} (${summary.cap_mode === "block" ? "blocca" : "avvisa"}).`} Lo cambia il proprietario.
        </p>
      )}
    </section>
  );
}

/** Loads the month summary once for both the cap and the «Consumi» blocks. */
export function useAiUsage(reloadKey = 0) {
  const [summary, setSummary] = useState<AiUsageSummary | null>(null);
  const [error, setError] = useState(false);
  const load = useCallback(() => {
    getAiUsageSummary().then((s) => { setSummary(s); setError(false); }).catch(() => setError(true));
  }, []);
  useEffect(load, [load, reloadKey]);
  return { summary, error, reload: load };
}

/** Monthly cap block (owner edits; the server enforces it too). */
export function AiCapPanel({ summary, canEdit, onSaved }: { summary: AiUsageSummary; canEdit: boolean; onSaved: () => void }) {
  const [capDraft, setCapDraft] = useState(summary.cap_eur === null ? "" : formatInputNumber(summary.cap_eur));
  const [modeDraft, setModeDraft] = useState<"warn" | "block">(summary.cap_mode);
  const [saving, setSaving] = useState(false);
  const [capError, setCapError] = useState<string | null>(null);
  useEffect(() => {
    setCapDraft(summary.cap_eur === null ? "" : formatInputNumber(summary.cap_eur));
    setModeDraft(summary.cap_mode);
  }, [summary.cap_eur, summary.cap_mode]);

  async function saveCap() {
    const cap = parseEuroInput(capDraft);
    if (cap === undefined) { setCapError(euroInputProblem(capDraft) ?? "Inserisci un importo in euro valido (es. 20 o 12,50), oppure lascia vuoto per nessun tetto."); return; }
    setSaving(true); setCapError(null);
    try { publishAiStatus(await setAiCap(cap, modeDraft)); onSaved(); }
    catch (e) { setCapError(e instanceof Error ? e.message : "Salvataggio non riuscito"); }
    finally { setSaving(false); }
  }
  return <AiCapView summary={summary} canEdit={canEdit} capDraft={capDraft} onCapDraft={setCapDraft} modeDraft={modeDraft} onModeDraft={setModeDraft} onSaveCap={saveCap} saving={saving} capError={capError} />;
}

/** «Consumi»: totals by feature and model, the last calls (5, then «Mostra tutte»). */
export function AiUsagePanel({ summary, onGoToPrices }: { summary: AiUsageSummary; onGoToPrices?: () => void }) {
  const [showAll, setShowAll] = useState(false);
  return <AiUsageView summary={summary} showAll={showAll} onToggleAll={() => setShowAll((v) => !v)} onGoToPrices={onGoToPrices} />;
}

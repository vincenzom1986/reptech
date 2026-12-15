import { useEffect, useState } from "react";
import { NonPrivateAccounts, NonPrivateImport, addNonPrivateAccount, getNonPrivateAccounts, importNonPrivateAccounts, removeNonPrivateAccount } from "@/api";
import { Button } from "@/components/ui/button";
import { FieldMessage } from "./FieldMessage";
import { PendingRecalcNotice } from "./PendingRecalcNotice";
import { Panel } from "./widgets";

const input = "h-8 w-full rounded-md border bg-background px-2 text-sm";
const itDateTime = (iso: string | null) => (iso ? new Date(`${iso}Z`).toLocaleString("it-IT") : "—");
const MAX_CHANNEL = 64;
const MAX_HANDLE = 100;
const MAX_NOTE = 200;

export interface NonPrivateDraft { channel: string; handle: string; category: string; note: string }
export const EMPTY_ACCOUNT_DRAFT: NonPrivateDraft = { channel: "", handle: "", category: "", note: "" };

/** Stessi controlli del server (`backend/app/reptech/non_private.py`), che ricontrolla. */
export function accountDraftError(d: NonPrivateDraft): string | null {
  if (!d.channel.trim()) return "Indica la fonte (es. Twitter).";
  if (!d.handle.trim().replace(/^@+/, "")) return "Indica l'account.";
  if (d.channel.trim().length > MAX_CHANNEL) return `La fonte non può superare ${MAX_CHANNEL} caratteri.`;
  if (d.handle.trim().length > MAX_HANDLE) return `L'account non può superare ${MAX_HANDLE} caratteri.`;
  if (!d.category) return "Scegli la categoria.";
  if (d.note.trim().length > MAX_NOTE) return `La nota non può superare ${MAX_NOTE} caratteri.`;
  return null;
}

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function importSummary(r: Pick<NonPrivateImport, "added" | "duplicates" | "invalid">): string {
  return `Caricamento concluso: ${plural(r.added, "voce aggiunta", "voci aggiunte")}, `
    + `${plural(r.duplicates, "doppione ignorato", "doppioni ignorati")}, `
    + `${plural(r.invalid.length, "riga non valida", "righe non valide")}.`;
}

/** Account non privati del progetto (testate e giornalisti, aziende, istituzioni, associazioni…): i loro
 *  post restano nei totali ma non tra le evidenze degli utenti privati. Tutti leggono l'elenco, solo il
 *  RepTech Supervisor lo modifica; i dati cambiano al «Ricalcola» successivo. */
export function NonPrivateAccountsCard({ projectId, reloadKey = 0 }: { projectId: number; reloadKey?: number }) {
  const [data, setData] = useState<NonPrivateAccounts | null>(null);
  const [draft, setDraft] = useState<NonPrivateDraft>(EMPTY_ACCOUNT_DRAFT);
  const [draftError, setDraftError] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [summary, setSummary] = useState<NonPrivateImport | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    getNonPrivateAccounts(projectId).then((d) => { if (alive) { setData(d); setLoadError(null); } })
      .catch((e) => alive && setLoadError(e.message));
    return () => { alive = false; };
  }, [projectId, reloadKey]);
  useEffect(() => { setDraft(EMPTY_ACCOUNT_DRAFT); setDraftError(null); setMsg(null); setSummary(null); }, [projectId]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMsg(null);
    try {
      const text = await action();
      setData(await getNonPrivateAccounts(projectId));
      setMsg({ ok: true, text });
    } catch (err) { setMsg({ ok: false, text: (err as Error).message }); }
    finally { setBusy(false); }
  }

  function add(e: React.FormEvent) {
    e.preventDefault();
    const bad = accountDraftError(draft);
    setDraftError(bad);
    if (bad) return;
    void run(async () => {
      await addNonPrivateAccount(projectId, { channel: draft.channel.trim(), handle: draft.handle.trim(),
        category: draft.category, note: draft.note.trim() || undefined });
      setDraft(EMPTY_ACCOUNT_DRAFT);
      setSummary(null);
      return "Voce aggiunta. I dati cambiano dopo «Ricalcola».";
    });
  }

  return (
    <Panel title="Account non privati"
      hint="Account che non sono utenti privati (testate e giornalisti, aziende, istituzioni, associazioni…), riconosciuti dalla coppia fonte + account. I loro post restano nei totali ma non tra le evidenze degli utenti privati né tra le risposte dell'ente a utenti privati. Dopo una modifica serve «Ricalcola».">
      {loadError && <p role="alert" className="text-sm text-destructive">{loadError}</p>}
      {!data && !loadError && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {data && (
        <NonPrivateAccountsView data={data} draft={draft} draftError={draftError} busy={busy} msg={msg} summary={summary}
          onDraft={(d) => { setDraft(d); setDraftError(null); setMsg(null); }} onAdd={add}
          onRemove={(a) => void run(async () => { await removeNonPrivateAccount(projectId, a.id); setSummary(null); return "Voce rimossa. I dati cambiano dopo «Ricalcola»."; })}
          onImport={(file) => void run(async () => { const r = await importNonPrivateAccounts(projectId, file); setSummary(r); return importSummary(r); })} />
      )}
    </Panel>
  );
}

/** Elenco, aggiunta, rimozione e caricamento da CSV (presentazionale: testato senza DOM). */
export function NonPrivateAccountsView({ data, draft, draftError, busy, msg, summary, onDraft, onAdd, onRemove, onImport }: {
  data: NonPrivateAccounts; draft: NonPrivateDraft; draftError: string | null; busy: boolean;
  msg: { ok: boolean; text: string } | null; summary: NonPrivateImport | null;
  onDraft: (d: NonPrivateDraft) => void; onAdd: (e: React.FormEvent) => void;
  onRemove: (a: NonPrivateAccounts["items"][number]) => void; onImport: (file: File) => void;
}) {
  return (
    <div className="space-y-3 text-sm">
      {data.pending_recalc && <PendingRecalcNotice reasons={data.pending_reasons ?? []} />}
      <p className="rounded-md border border-border bg-muted/30 p-2 text-xs text-muted-foreground">
        Dopo una modifica serve «Ricalcola» (scheda «Arricchimento RepTech»): fino ad allora i dati restano quelli di prima.
        Inserire solo account con ruolo pubblico o professionale; lo stesso nome su un'altra fonte è un altro account.
      </p>
      {data.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nessun account in elenco: tutti gli autori dei post che non sono enti contano come utenti privati (salvo quelli che la fonte dichiara non privati).</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">Account non privati del progetto</caption>
            <thead className="text-muted-foreground">
              <tr className="border-b">
                <th scope="col" className="py-1 pr-3 font-medium">Fonte</th>
                <th scope="col" className="py-1 pr-3 font-medium">Account</th>
                <th scope="col" className="py-1 pr-3 font-medium">Categoria</th>
                <th scope="col" className="py-1 pr-3 font-medium">Nota</th>
                <th scope="col" className="py-1 pr-3 font-medium">Inserito da</th>
                <th scope="col" className="py-1 pr-3 font-medium">Data</th>
                {data.editable && <th scope="col" className="py-1 font-medium"><span className="sr-only">Azioni</span></th>}
              </tr>
            </thead>
            <tbody>
              {data.items.map((a) => (
                <tr key={a.id} className="border-b last:border-0">
                  <td className="py-1 pr-3">{a.channel}</td>
                  <td className="py-1 pr-3 font-medium">{a.handle}</td>
                  <td className="py-1 pr-3">{a.category_label}</td>
                  <td className="py-1 pr-3">{a.note ?? "—"}</td>
                  <td className="py-1 pr-3">{a.created_by ?? "—"}</td>
                  <td className="py-1 pr-3">{itDateTime(a.created_at)}</td>
                  {data.editable && (
                    <td className="py-1 text-right">
                      <Button type="button" size="sm" variant="ghost" className="h-7" disabled={busy}
                        aria-label={`Rimuovi ${a.handle} (${a.channel}) dagli account non privati`} onClick={() => onRemove(a)}>Rimuovi</Button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data.editable ? (
        <>
          <form className="space-y-2" onSubmit={onAdd} noValidate aria-label="Aggiungi un account non privato">
            <div className="grid gap-3 sm:grid-cols-4">
              <div>
                <label htmlFor="npa-channel" className="block text-xs text-muted-foreground">Fonte</label>
                <input id="npa-channel" name="channel" className={input} value={draft.channel} placeholder="es. Twitter" maxLength={MAX_CHANNEL}
                  aria-describedby={draftError ? "npa-err" : undefined} onChange={(e) => onDraft({ ...draft, channel: e.target.value })} />
              </div>
              <div>
                <label htmlFor="npa-handle" className="block text-xs text-muted-foreground">Account</label>
                <input id="npa-handle" name="handle" className={input} value={draft.handle} placeholder="es. @testata" maxLength={MAX_HANDLE}
                  aria-describedby={draftError ? "npa-err" : undefined} onChange={(e) => onDraft({ ...draft, handle: e.target.value })} />
              </div>
              <div>
                <label htmlFor="npa-category" className="block text-xs text-muted-foreground">Categoria (obbligatoria)</label>
                <select id="npa-category" name="category" required className={input} value={draft.category}
                  aria-describedby={draftError ? "npa-err" : undefined} onChange={(e) => onDraft({ ...draft, category: e.target.value })}>
                  <option value="">Scegli…</option>
                  {data.categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="npa-note" className="block text-xs text-muted-foreground">Nota (facoltativa)</label>
                <input id="npa-note" name="note" className={input} value={draft.note} maxLength={MAX_NOTE}
                  onChange={(e) => onDraft({ ...draft, note: e.target.value })} />
              </div>
            </div>
            <FieldMessage id="npa-err" message={draftError} />
            <Button type="submit" size="sm" disabled={busy}>Aggiungi</Button>
          </form>
          <div>
            <label htmlFor="npa-file" className="block text-xs text-muted-foreground">Carica da file CSV</label>
            <input id="npa-file" type="file" accept=".csv,text/csv" disabled={busy} className="text-xs" aria-describedby="npa-file-hint"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) onImport(f); e.target.value = ""; }} />
            <p id="npa-file-hint" className="mt-0.5 text-xs text-muted-foreground">
              Prima riga con le colonne fonte, account, categoria, nota (separatore «;» o «,»; la nota può mancare). Categorie: {data.categories.map((c) => c.id).join(", ")}.
              Le righe valide si aggiungono anche se altre non lo sono; i doppioni si ignorano.
            </p>
          </div>
        </>
      ) : (
        <p className="text-xs text-muted-foreground">Solo il RepTech Supervisor può modificare l'elenco.</p>
      )}
      {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-xs text-pos" : "text-xs text-destructive"}>{msg.text}</span>}
      {summary && (
        <div role="status" className="rounded-md border border-border p-2 text-xs">
          <p className="font-medium">{importSummary(summary)}</p>
          {summary.invalid.length > 0 && (
            <ul className="mt-1 list-disc pl-4 text-muted-foreground">
              {summary.invalid.map((x) => <li key={x.line}>Riga {x.line}: {x.error}</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import { getIndexConfig, getLensOwners, updateIndexConfig, type IndexConfigData } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatInt } from "@/lib/formatNumber";
import type { LensOwner } from "@/lib/lens/types";
import { MAX_OWN_ACCOUNTS, addAccount, buildOwnSavePayload, removeAccount, suggestAccounts, withPending } from "@/lib/ownAccounts";
import { TimeoutError, withTimeout } from "@/lib/withTimeout";

const msg = (e: unknown) => (e instanceof TimeoutError ? "il server non risponde, riprova tra poco" : e instanceof Error ? e.message : "Operazione non riuscita");
export const NO_OWNERS_TEXT = "Nessun account dei post nei dati importati: aggiungi i tuoi a mano.";

export interface OwnAccountsViewProps {
  list: string[];
  draft: string;
  onDraft: (v: string) => void;
  onAdd: (raw: string) => void;
  onRemove: (k: string) => void;
  /** null = still loading */
  suggestions: LensOwner[] | null;
  /** the data has no thread owners at all (not just: all already in the list) */
  noOwners?: boolean;
  error: string | null;
  saved: boolean;
  saving: boolean;
  onSave: () => void;
}

/** Pure view of the editor (tested with renderToStaticMarkup). */
export function OwnAccountsView({ list, draft, onDraft, onAdd, onRemove, suggestions, noOwners, error, saved, saving, onSave }: OwnAccountsViewProps) {
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Gli account del brand (per esempio quello ufficiale e quelli dei prodotti). Con «Escludi i miei account» nella barra dei filtri spariscono i loro post e le loro risposte, e restano i commenti dei clienti. Massimo {MAX_OWN_ACCOUNTS} account.
      </p>
      {list.length === 0 ? <p className="text-sm text-muted-foreground">Nessun account nell'elenco.</p> : (
        <ul className="flex flex-wrap gap-2" aria-label="I miei account">
          {list.map((k) => (
            <li key={k} className="flex items-center gap-1 rounded-full border border-border bg-background py-0.5 pl-3 pr-1 text-sm">
              @{k}
              <Button type="button" size="sm" variant="ghost" className="h-6 px-2" aria-label={`Rimuovi @${k}`} onClick={() => onRemove(k)}>×</Button>
            </li>
          ))}
        </ul>
      )}
      <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => { e.preventDefault(); onAdd(draft); }}>
        <Input aria-label="Nome dell'account" className="w-56" placeholder="@account" value={draft} onChange={(e) => onDraft(e.target.value)} />
        <Button type="submit" size="sm" variant="outline" disabled={list.length >= MAX_OWN_ACCOUNTS}>Aggiungi</Button>
      </form>
      <section aria-label="Suggeriti dai tuoi dati" className="space-y-2 rounded-lg border border-border p-3">
        <h4 className="text-[13px] font-semibold">Suggeriti dai tuoi dati</h4>
        {suggestions === null ? <p className="text-xs text-muted-foreground">Cerco gli account dei post nei dati…</p>
          : noOwners ? <p className="text-xs text-muted-foreground">{NO_OWNERS_TEXT}</p>
          : suggestions.length === 0 ? <p className="text-xs text-muted-foreground">Nessun altro account dei post nei dati.</p> : (
            <div className="flex flex-wrap gap-2">
              {suggestions.map((o) => (
                <Button key={o.k} type="button" size="sm" variant="outline" disabled={list.length >= MAX_OWN_ACCOUNTS}
                  aria-label={`Aggiungi @${o.n} (${formatInt(o.c)} mention)`} onClick={() => onAdd(o.k)}>
                  + @{o.n} <span className="text-muted-foreground">· {formatInt(o.c)}</span>
                </Button>
              ))}
            </div>
          )}
      </section>
      {error && <p role="alert" className="text-sm text-neg">{error}</p>}
      {saved && <p role="status" className="text-sm text-pos">Salvato. Il filtro «Escludi i miei account» è nella barra dei filtri.</p>}
      <Button type="button" disabled={saving} onClick={onSave}>{saving ? "Salvataggio…" : "Salva"}</Button>
    </div>
  );
}

/** «Account del brand» editor (admin/owner only: the caller gates it). Writes `own_accounts` back into the whole index config. */
export function OwnAccountsManager({ projectId, onChanged }: { projectId: number; onChanged?: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [list, setList] = useState<string[]>([]);
  const [owners, setOwners] = useState<LensOwner[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const busy = useRef(false);

  useEffect(() => {
    let alive = true;
    setLoadError(null);
    // the config is small: the editor opens as soon as it arrives (the owners are loaded on their own, see below)
    withTimeout(getIndexConfig(projectId), 20_000)
      .then((c) => { if (!alive) return; setConfig(c); setList(c.own_accounts ?? []); })
      .catch((e) => { if (alive) setLoadError(msg(e)); });
    // light endpoint (no rows); without it there are just no suggestions
    getLensOwners(projectId).then((o) => { if (alive) setOwners(o); }).catch(() => { if (alive) setOwners([]); });
    return () => { alive = false; };
  }, [projectId, attempt]);

  const onAdd = (raw: string) => {
    const r = addAccount(list, raw);
    setError(r.error); setSaved(false);
    if (!r.error) { setList(r.list); setDraft(""); }
  };

  const save = async () => {
    if (busy.current || !config) return;
    // the text typed and not yet added is part of what the user wants to save
    const pending = withPending(list, draft);
    if (pending.error) { setError(pending.error); setSaved(false); return; }
    busy.current = true;
    try {
      setError(null); setSaved(false); setSaving(true);
      // re-read right before the PUT: the whole config is written back, so a change made elsewhere meanwhile must not be lost
      const fresh = await getIndexConfig(projectId);
      const next = await updateIndexConfig(projectId, buildOwnSavePayload(fresh, pending.list));
      setConfig(next); setList(next.own_accounts ?? []); setDraft(""); setSaved(true); onChanged?.();
    } catch (e) { setError(msg(e)); }
    finally { busy.current = false; setSaving(false); }
  };

  if (loadError) {
    return (
      <div className="space-y-2">
        <p role="alert" className="text-sm text-neg">Impossibile caricare gli account: {loadError}</p>
        <Button type="button" size="sm" variant="outline" onClick={() => setAttempt((n) => n + 1)}>Riprova</Button>
      </div>
    );
  }
  if (!config) return <p className="text-sm text-muted-foreground">Caricamento…</p>;
  return (
    <OwnAccountsView list={list} draft={draft} onDraft={setDraft} onAdd={onAdd}
      onRemove={(k) => { setSaved(false); setError(null); setList((l) => removeAccount(l, k)); }}
      suggestions={owners === null ? null : suggestAccounts(owners, list)} noOwners={owners !== null && owners.length === 0} error={error} saved={saved} saving={saving} onSave={save} />
  );
}

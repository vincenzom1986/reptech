import { useEffect, useRef, useState } from "react";
import { DirectoryFormat, ServiceConfig, getServiceConfig, listDirectoryImports, saveServiceConfig, uploadDirectoryFile } from "@/api";
import { Button, Card, CardContent, CardHeader, DataTable, FormField, InlineMessage, NativeSelect, PageHeader, StatusBadge, TextInput } from "@/design-system";
import { ImportKind, ImportResult, KIND_LABEL, OUTCOME_LABEL, OUTCOME_VARIANT, dateTimeIt, importSummary } from "@/lib/service";

const list = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

/** Flussi di anagrafica utenti e ruoli forniti dalla Banca (RNF-INT-OBB-004/005): esito delle
 *  elaborazioni, caricamento manuale con anteprima, tracciato dei file (definito in fase di impianto). */
export function DirectoryAdmin() {
  const [rows, setRows] = useState<ImportResult[] | null>(null);
  const [cfg, setCfg] = useState<ServiceConfig["directory"] | null>(null);
  const [kind, setKind] = useState<ImportKind>("users");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cfgMsg, setCfgMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [detail, setDetail] = useState<number | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const reload = () => listDirectoryImports().then(setRows).catch((e) => setError(e.message));
  useEffect(() => {
    reload();
    getServiceConfig().then((c) => setCfg(c.directory)).catch(() => undefined);
  }, []);

  async function send(dryRun: boolean) {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const r = await uploadDirectoryFile(kind, file, dryRun);
      setResult(r);
      if (!dryRun) {
        setFile(null);
        if (input.current) input.current.value = "";
        reload();
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function saveFormat(e: React.FormEvent) {
    e.preventDefault();
    try {
      setCfg((await saveServiceConfig({ directory: cfg })).directory);
      setCfgMsg({ ok: true, text: "Tracciato salvato." });
    } catch (err) {
      setCfgMsg({ ok: false, text: (err as Error).message });
    }
  }
  const setFmt = (k: ImportKind, patch: Partial<DirectoryFormat>) => cfg && setCfg({ ...cfg, [k]: { ...cfg[k], ...patch } });

  return (
    <div className="-m-6 min-h-full">
      <PageHeader band title="Anagrafica e ruoli da file" subtitle="Utenti e ruoli degli utenti della Banca arrivano dai file trasmessi ogni giorno: qui se ne vede l'esito" />
      <div className="space-y-6 p-6">
        <Card>
          <CardHeader title="Elaborazioni" description="Flussi giornalieri e caricamenti manuali, dal più recente." />
          {rows?.length ? (
            <DataTable caption="Esito delle elaborazioni dei file di anagrafica e ruoli" rows={rows} rowKey={(r) => String(r.id)} columns={[
              { key: "when", header: "Quando", cell: (r) => (r.created_at ? dateTimeIt(r.created_at) : "—") },
              { key: "kind", header: "File", cell: (r) => <><div>{KIND_LABEL[r.kind]}</div><div className="text-xs text-muted-foreground">{r.filename ?? "—"}</div></> },
              { key: "origin", header: "Origine", cell: (r) => (r.origin === "flusso" ? "Flusso giornaliero" : `Caricato da ${r.run_by ?? "—"}`) },
              { key: "outcome", header: "Esito", cell: (r) => <StatusBadge variant={OUTCOME_VARIANT[r.outcome]}>{OUTCOME_LABEL[r.outcome]}</StatusBadge> },
              { key: "sum", header: "Risultato", cell: (r) => (
                <div>
                  <div>{importSummary(r)}</div>
                  {r.errors.length > 0 && (
                    <button type="button" className="text-xs text-primary hover:underline" aria-expanded={detail === r.id}
                      onClick={() => setDetail(detail === r.id ? null : r.id ?? null)}>
                      {detail === r.id ? "Nascondi gli errori" : `Mostra gli errori (${r.errors.length})`}
                    </button>
                  )}
                  {detail === r.id && <Errors errors={r.errors} />}
                </div>) },
            ]} />
          ) : <CardContent><p className="pt-4 text-sm text-muted-foreground">{rows ? "Nessuna elaborazione registrata." : "Caricamento…"}</p></CardContent>}
        </Card>

        <Card>
          <CardHeader title="Carica un file" description="Per rielaborare un file corretto senza aspettare il flusso del giorno dopo. Il file è completo, non a variazioni: chi non c'è perde l'accesso o il ruolo." />
          <CardContent>
            <div className="space-y-3 pt-4">
              <div className="grid gap-3 sm:grid-cols-[minmax(0,14rem)_minmax(0,1fr)]">
                <FormField id="dir-kind" label="Contenuto del file">
                  <NativeSelect value={kind} onChange={(e) => { setKind(e.target.value as ImportKind); setResult(null); }}>
                    <option value="users">Anagrafica utenti</option>
                    <option value="roles">Ruoli</option>
                  </NativeSelect>
                </FormField>
                <FormField id="dir-file" label="File" helper={cfg ? `Formato atteso: ${cfg[kind].format.toUpperCase()}` : undefined}>
                  <input ref={input} type="file" accept=".csv,.json,.xml,.txt" className="text-sm"
                    onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} />
                </FormField>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <Button size="sm" variant="outline" disabled={!file || busy} onClick={() => send(true)}>Anteprima</Button>
                <Button size="sm" disabled={!file || busy || !result?.dry_run || result.outcome === "rejected"} onClick={() => send(false)}>Applica</Button>
                {!result?.dry_run && file && <span className="text-xs text-muted-foreground">Prima di applicare guarda l'anteprima.</span>}
                {error && <InlineMessage tone="error">{error}</InlineMessage>}
              </div>
              {result && (
                <div className="rounded-md border border-border p-3 text-sm" role="status">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge variant={OUTCOME_VARIANT[result.outcome]}>{OUTCOME_LABEL[result.outcome]}</StatusBadge>
                    <span className="font-medium">{result.dry_run ? "Anteprima (nulla è stato modificato)" : "File applicato"}</span>
                    <span>{importSummary(result)}</span>
                  </div>
                  {result.errors.length > 0 && <Errors errors={result.errors} />}
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader title="Tracciato dei file" description="Le specifiche di dettaglio le fornisce la Banca nella fase di impianto: si impostano qui, senza modifiche al programma." />
          <CardContent>
            {cfg ? (
              <form onSubmit={saveFormat} className="space-y-4 pt-4">
                <div className="grid gap-6 lg:grid-cols-2">
                  {(["users", "roles"] as const).map((k) => (
                    <fieldset key={k} className="space-y-3 rounded-md border border-border p-3">
                      <legend className="px-1 text-sm font-medium">{KIND_LABEL[k]}</legend>
                      <div className="grid gap-3 sm:grid-cols-3">
                        <FormField id={`fmt-${k}-format`} label="Formato">
                          <NativeSelect value={cfg[k].format} onChange={(e) => setFmt(k, { format: e.target.value as DirectoryFormat["format"] })}>
                            <option value="csv">CSV</option><option value="json">JSON</option><option value="xml">XML</option>
                          </NativeSelect>
                        </FormField>
                        {cfg[k].format === "csv" && <FormField id={`fmt-${k}-delim`} label="Separatore"><TextInput maxLength={1} value={cfg[k].delimiter} onChange={(e) => setFmt(k, { delimiter: e.target.value })} /></FormField>}
                        {cfg[k].format === "json" && <FormField id={`fmt-${k}-records`} label="Chiave dell'elenco"><TextInput value={cfg[k].records} onChange={(e) => setFmt(k, { records: e.target.value })} /></FormField>}
                        {cfg[k].format === "xml" && <FormField id={`fmt-${k}-record`} label="Elemento della riga"><TextInput value={cfg[k].record} onChange={(e) => setFmt(k, { record: e.target.value })} /></FormField>}
                        <FormField id={`fmt-${k}-enc`} label="Codifica"><TextInput value={cfg[k].encoding} onChange={(e) => setFmt(k, { encoding: e.target.value })} /></FormField>
                      </div>
                      <FormField id={`fmt-${k}-email`} label="Campo dell'e-mail aziendale" helper="È l'identificativo dell'utente, lo stesso usato nell'accesso federato.">
                        <TextInput value={cfg[k].email_field} onChange={(e) => setFmt(k, { email_field: e.target.value })} />
                      </FormField>
                      {k === "users" ? (
                        <FormField id="fmt-users-name" label="Campi del nome (separati da virgola)" helper="Gli altri campi del file sono conservati come dati di anagrafica.">
                          <TextInput value={(cfg.users.name_fields ?? []).join(", ")} onChange={(e) => setFmt("users", { name_fields: list(e.target.value) })} />
                        </FormField>
                      ) : (
                        <>
                          <FormField id="fmt-roles-role" label="Campo del ruolo"><TextInput value={cfg.roles.role_field ?? ""} onChange={(e) => setFmt("roles", { role_field: e.target.value })} /></FormField>
                          <FormField id="fmt-roles-user" label="Codici che valgono RepTech User (separati da virgola)"><TextInput value={(cfg.roles.user_codes ?? []).join(", ")} onChange={(e) => setFmt("roles", { user_codes: list(e.target.value) })} /></FormField>
                          <FormField id="fmt-roles-sup" label="Codici che valgono RepTech Supervisor (separati da virgola)"><TextInput value={(cfg.roles.supervisor_codes ?? []).join(", ")} onChange={(e) => setFmt("roles", { supervisor_codes: list(e.target.value) })} /></FormField>
                        </>
                      )}
                    </fieldset>
                  ))}
                </div>
                <FormField id="fmt-max" label="Soglia di sicurezza (%)" className="max-w-md"
                  helper="Un file che toglierebbe l'accesso o il ruolo a più di questa quota di utenti è respinto per intero, perché probabilmente incompleto.">
                  <TextInput type="number" min={1} max={100} value={cfg.max_removal_pct} onChange={(e) => setCfg({ ...cfg, max_removal_pct: Number(e.target.value) })} />
                </FormField>
                <div className="flex items-center gap-3">
                  <Button type="submit" size="sm">Salva il tracciato</Button>
                  {cfgMsg && <InlineMessage tone={cfgMsg.ok ? "success" : "error"}>{cfgMsg.text}</InlineMessage>}
                </div>
              </form>
            ) : <p className="pt-4 text-sm text-muted-foreground">Caricamento…</p>}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function Errors({ errors }: { errors: ImportResult["errors"] }) {
  return (
    <ul className="mt-2 max-h-48 space-y-0.5 overflow-y-auto text-xs text-neg">
      {errors.map((e, i) => <li key={i}>{e.row != null ? `Riga ${e.row}: ` : ""}{e.error}</li>)}
    </ul>
  );
}

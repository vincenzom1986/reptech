import { useEffect, useState } from "react";
import { AlertTriangle, Download, ShieldCheck, ShieldAlert } from "lucide-react";
import { AuditQuery, auditAlerts, auditEventTypes, exportAudit, listAudit, verifyAudit } from "@/api";
import { Button } from "@/components/ui/button";
import { saveBlob } from "@/lib/reptechFormat";
import { auditDetailText } from "@/lib/auditFormat";
import { Panel } from "../widgets";
import { DateFieldIt } from "@/components/lens/DateFieldIt";

const PAGE = 50;
const GROUPS = [
  { id: "", label: "Tutti gli eventi" }, { id: "auth", label: "Accessi" }, { id: "access", label: "Accessi negati" },
  { id: "org", label: "Utenti e ruoli" }, { id: "config", label: "Configurazioni" }, { id: "project", label: "Progetti" },
  { id: "data", label: "Conservazione dei dati" },
  { id: "audit", label: "Registro" },
];


/** Registro di sicurezza (RNF-SEC-OBB-010/011/012): consultazione, filtri, esportazione, integrità. */
export function AuditLog() {
  const [q, setQ] = useState<AuditQuery>({});
  const [draft, setDraft] = useState<AuditQuery>({});
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<Awaited<ReturnType<typeof listAudit>> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [labels, setLabels] = useState<{ event: string; label: string }[]>([]);
  const [alerts, setAlerts] = useState<Awaited<ReturnType<typeof auditAlerts>> | null>(null);
  const [chain, setChain] = useState<Awaited<ReturnType<typeof verifyAudit>> | null>(null);

  useEffect(() => {
    auditEventTypes().then(setLabels).catch(() => setLabels([]));
    auditAlerts().then(setAlerts).catch(() => setAlerts(null));
  }, []);
  useEffect(() => {
    setError(null);
    listAudit(q, PAGE, offset).then(setData).catch((e) => setError(e.message));
  }, [q, offset]);

  const apply = (e: React.FormEvent) => { e.preventDefault(); setOffset(0); setQ(draft); };
  const input = "h-8 rounded-md border bg-background px-2 text-sm";
  return (
    <div className="space-y-4">
      {alerts && (
        <div role="status" className={`flex items-start gap-2 rounded-md border p-3 text-sm ${alerts.alert ? "border-destructive/50 bg-destructive/5" : "border-border"}`}>
          {alerts.alert ? <AlertTriangle className="mt-0.5 h-4 w-4 text-destructive" /> : <ShieldCheck className="mt-0.5 h-4 w-4 text-pos" />}
          <span>
            Ultime {alerts.hours} ore: <b>{alerts.failed_logins}</b> accessi falliti, <b>{alerts.locked_accounts}</b> account bloccati,{" "}
            <b>{alerts.denied_access}</b> accessi negati a risorse.
            {alerts.alert && " Verificare: attività anomala."}
          </span>
        </div>
      )}
      <Panel title="Registro di sicurezza" hint="Accessi riusciti e falliti, blocchi per troppi tentativi, accessi negati, modifiche di utenti, ruoli e configurazioni. Il registro è in sola aggiunta: nessuno può modificarlo o cancellarlo dall'applicazione e ogni riga contiene l'impronta della precedente, così una manomissione è rilevabile con «Verifica integrità»."
        action={
          <div className="flex gap-1">
            <Button size="sm" variant="outline" className="h-7" onClick={() => verifyAudit().then(setChain).catch((e) => setError(e.message))}>Verifica integrità</Button>
            <Button size="sm" variant="outline" className="h-7" onClick={() => exportAudit(q).then((b) => saveBlob(b, "registro-sicurezza.csv")).catch((e) => setError(e.message))}>
              <Download className="mr-1 h-3.5 w-3.5" /> CSV
            </Button>
          </div>
        }>
        {chain && (
          <p role="status" className={`mb-3 flex items-center gap-1.5 text-sm ${chain.ok ? "text-pos" : "text-destructive"}`}>
            {chain.ok ? <ShieldCheck className="h-4 w-4" /> : <ShieldAlert className="h-4 w-4" />}
            {chain.ok ? `Registro integro: ${chain.checked.toLocaleString("it-IT")} eventi verificati.`
              : `Catena interrotta all'evento ${chain.broken_at}: il registro è stato alterato.`}
          </p>
        )}
        <form className="mb-3 flex flex-wrap items-end gap-2 text-sm" onSubmit={apply} aria-label="Filtri del registro">
          <div><label htmlFor="au-ev" className="block text-xs text-muted-foreground">Evento</label>
            <select id="au-ev" className={input} value={draft.event ?? ""} onChange={(e) => setDraft({ ...draft, event: e.target.value })}>
              {GROUPS.map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}
              <optgroup label="Evento specifico">
                {labels.map((l) => <option key={l.event} value={l.event}>{l.label}</option>)}
              </optgroup>
            </select></div>
          <div><label htmlFor="au-out" className="block text-xs text-muted-foreground">Esito</label>
            <select id="au-out" className={input} value={draft.outcome ?? ""} onChange={(e) => setDraft({ ...draft, outcome: e.target.value })}>
              <option value="">Tutti</option><option value="ok">Riuscito</option><option value="fail">Fallito / negato</option>
            </select></div>
          <div><label htmlFor="au-user" className="block text-xs text-muted-foreground">Utente (e-mail)</label>
            <input id="au-user" className={input} value={draft.user ?? ""} onChange={(e) => setDraft({ ...draft, user: e.target.value })} /></div>
          <div><DateFieldIt id="au-from" label="Dal" value={draft.from ?? ""} allowEmpty labelClassName="block text-xs text-muted-foreground"
            inputClassName="h-8 w-36 rounded-md px-2 text-sm" onChange={(v) => setDraft({ ...draft, from: v })} /></div>
          <div><DateFieldIt id="au-to" label="Al" value={draft.to ?? ""} allowEmpty labelClassName="block text-xs text-muted-foreground"
            inputClassName="h-8 w-36 rounded-md px-2 text-sm" onChange={(v) => setDraft({ ...draft, to: v })} /></div>
          <Button type="submit" size="sm" className="h-8">Applica</Button>
        </form>
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        {!data && !error && <p className="text-sm text-muted-foreground">Caricamento…</p>}
        {data && data.rows.length === 0 && <p className="text-sm text-muted-foreground">Nessun evento con questi filtri.</p>}
        {data && data.rows.length > 0 && (
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Eventi del registro">
            <table className="w-full text-sm">
              <caption className="sr-only">Eventi del registro di sicurezza, dal più recente</caption>
              <thead className="text-xs text-muted-foreground">
                <tr><th scope="col" className="py-1 text-left font-medium">Data e ora (UTC)</th><th scope="col" className="text-left font-medium">Evento</th>
                  <th scope="col" className="text-left font-medium">Esito</th><th scope="col" className="text-left font-medium">Utente</th>
                  <th scope="col" className="text-left font-medium">IP</th><th scope="col" className="text-left font-medium">Dettaglio</th></tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.id} className="border-t align-top">
                    <td className="py-1 pr-2 tabular-nums whitespace-nowrap">{r.ts.replace("T", " ").slice(0, 19)}</td>
                    <td className="pr-2">{r.label}</td>
                    <td className={`pr-2 ${r.outcome === "fail" ? "text-neg font-medium" : ""}`}>{r.outcome === "fail" ? "fallito" : "riuscito"}</td>
                    <td className="pr-2">{r.user ?? "—"}</td>
                    <td className="pr-2 tabular-nums">{r.ip ?? "—"}</td>
                    <td className="text-xs text-muted-foreground">{auditDetailText(r.detail)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > PAGE && (
          <div className="mt-3 flex items-center justify-between text-xs text-muted-foreground">
            <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} di {data.total.toLocaleString("it-IT")}</span>
            <div className="flex gap-1">
              <Button size="sm" variant="outline" className="h-7" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Precedenti</Button>
              <Button size="sm" variant="outline" className="h-7" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Successivi</Button>
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}

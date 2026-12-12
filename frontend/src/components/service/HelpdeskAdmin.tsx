import { useEffect, useState } from "react";
import { ServiceConfig, SupportRequest, getServiceConfig, listSupport, saveServiceConfig } from "@/api";
import { Button, Card, CardContent, CardHeader, DataTable, FormField, InlineMessage, PageHeader, StatusBadge, TextInput } from "@/design-system";
import { dateTimeIt } from "@/lib/service";

type Hd = ServiceConfig["helpdesk"];
const FIELDS: Array<{ key: keyof Hd; label: string; helper?: string; type?: string }> = [
  { key: "tollfree", label: "Numero verde (utenti nazionali)", helper: "Senza onere per chi chiama." },
  { key: "international", label: "Numero tradizionale (utenti esteri)" },
  { key: "hours", label: "Orario di presidio" },
  { key: "languages", label: "Lingue del supporto" },
  { key: "email", label: "Casella dell'Help Desk", type: "email", helper: "Le richieste del form sono inoltrate qui; senza indirizzo restano solo in questo elenco." },
];

/** Help Desk (RNF-LIV-OBB-006): contatti mostrati agli utenti in «Assistenza» e richieste arrivate dal form. */
export function HelpdeskAdmin() {
  const [hd, setHd] = useState<Hd | null>(null);
  const [rows, setRows] = useState<SupportRequest[] | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => {
    getServiceConfig().then((c) => setHd(c.helpdesk)).catch((e) => setMsg({ ok: false, text: e.message }));
    listSupport("all").then(setRows).catch(() => setRows([]));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      setHd((await saveServiceConfig({ helpdesk: hd })).helpdesk);
      setMsg({ ok: true, text: "Contatti salvati." });
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    }
  }

  return (
    <div className="-m-6 min-h-full">
      <PageHeader band title="Help Desk" subtitle="Contatti mostrati agli utenti e richieste ricevute dal form online" />
      <div className="space-y-6 p-6">
        <Card>
          <CardHeader title="Contatti e orari" description="Compaiono nella pagina «Assistenza» e nei manuali utente." />
          <CardContent>
            <form onSubmit={save} className="max-w-2xl pt-2">
              {FIELDS.map((f) => (
                <FormField key={f.key} id={`hd-${f.key}`} label={f.label} helper={f.helper} inline>
                  <TextInput type={f.type ?? "text"} value={hd?.[f.key] ?? ""} disabled={!hd}
                    onChange={(e) => hd && setHd({ ...hd, [f.key]: e.target.value })} />
                </FormField>
              ))}
              <div className="flex items-center gap-3 pt-2">
                <Button type="submit" size="sm" disabled={!hd}>Salva</Button>
                {msg && <InlineMessage tone={msg.ok ? "success" : "error"}>{msg.text}</InlineMessage>}
              </div>
            </form>
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Richieste ricevute" description="Le ultime 200, dalla più recente." />
          {rows?.length ? (
            <DataTable caption="Richieste all'Help Desk" rows={rows} rowKey={(r) => r.reference} columns={[
              { key: "ref", header: "Riferimento", cell: (r) => <span className="font-mono">{r.reference}</span> },
              { key: "when", header: "Ricevuta", cell: (r) => (r.created_at ? dateTimeIt(r.created_at) : "—") },
              { key: "from", header: "Da", cell: (r) => r.email },
              { key: "kind", header: "Tipo", cell: (r) => <StatusBadge variant={r.kind === "malfunzionamento" ? "warning" : "info"}>{r.kind === "malfunzionamento" ? "Malfunzionamento" : "Supporto all'uso"}</StatusBadge> },
              { key: "lang", header: "Lingua", cell: (r) => (r.lang === "en" ? "English" : "Italiano") },
              { key: "subject", header: "Oggetto", cell: (r) => (
                <div>
                  <button type="button" className="text-left text-primary hover:underline" aria-expanded={open === r.reference}
                    onClick={() => setOpen(open === r.reference ? null : r.reference)}>{r.subject}</button>
                  {open === r.reference && <p className="mt-1 whitespace-pre-wrap text-muted-foreground">{r.body}</p>}
                </div>) },
              { key: "fw", header: "Inoltro", cell: (r) => (r.forwarded ? "inoltrata" : "non inoltrata") },
            ]} />
          ) : <CardContent><p className="pt-4 text-sm text-muted-foreground">{rows ? "Nessuna richiesta ricevuta." : "Caricamento…"}</p></CardContent>}
        </Card>
      </div>
    </div>
  );
}

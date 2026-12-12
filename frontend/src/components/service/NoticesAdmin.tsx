import { useEffect, useState } from "react";
import { ServiceConfig, cancelNotice, createNotice, getServiceConfig, listNotices, saveServiceConfig } from "@/api";
import { Button, Card, CardContent, CardHeader, ConfirmDialog, DataTable, FormField, InlineMessage, PageHeader, StatusBadge, TextInput } from "@/design-system";
import { Notice, dateTimeIt, localToIso, noticeFormError, noticeMailOutcome, underNotice } from "@/lib/service";

const STATE_VARIANT = { programmato: "info", "in corso": "warning", concluso: "neutral", annullato: "neutral" } as const;

/** Avvisi di manutenzione (RNF-LIV-OBB-002): l'avviso compare a tutti in cima alla pagina e parte via
 *  e-mail ai referenti della Banca; va pubblicato almeno 24 ore prima. */
export function NoticesAdmin({ onChanged }: { onChanged: () => void }) {
  const [rows, setRows] = useState<Notice[] | null>(null);
  const [cfg, setCfg] = useState<ServiceConfig | null>(null);
  const [contacts, setContacts] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [message, setMessage] = useState("");
  const [msg, setMsg] = useState<{ tone: "success" | "error" | "info"; text: string } | null>(null);
  const [contactsMsg, setContactsMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [toCancel, setToCancel] = useState<Notice | null>(null);
  const [touched, setTouched] = useState(false);

  const reload = () => listNotices().then(setRows).catch((e) => setMsg({ tone: "error", text: e.message }));
  useEffect(() => {
    reload();
    getServiceConfig().then((c) => { setCfg(c); setContacts(c.maintenance.contacts.join("\n")); }).catch(() => undefined);
  }, []);

  const formError = touched ? noticeFormError(start, end) : null;
  const late = !noticeFormError(start, end) && underNotice(start);

  async function publish(e: React.FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (noticeFormError(start, end)) return;
    try {
      const n = await createNotice(localToIso(start)!, localToIso(end)!, message.trim());
      const mail = noticeMailOutcome(n);
      setMsg({ tone: mail.ok ? "success" : "error", text: `Avviso pubblicato. ${mail.text}` });
      setStart(""); setEnd(""); setMessage(""); setTouched(false);
      reload(); onChanged();
    } catch (err) {
      setMsg({ tone: "error", text: (err as Error).message });
    }
  }

  async function saveContacts() {
    try {
      const c = await saveServiceConfig({ maintenance: { contacts: contacts.split(/[\s,;]+/).filter(Boolean) } });
      setCfg(c); setContacts(c.maintenance.contacts.join("\n"));
      setContactsMsg({ ok: true, text: "Referenti salvati." });
    } catch (err) {
      setContactsMsg({ ok: false, text: (err as Error).message });
    }
  }

  return (
    <div className="-m-6 min-h-full">
      <PageHeader band title="Avvisi di manutenzione" subtitle="Avvisi di indisponibilità sulla dashboard e via e-mail ai referenti della Banca" />
      <div className="grid gap-6 p-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title="Nuovo avviso" description="Compare subito a tutti gli utenti, in cima a ogni pagina, fino alla fine della manutenzione." />
          <CardContent>
            <form onSubmit={publish} className="space-y-3 pt-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="mn-start" label="Inizio" required helper="Data e ora locali di questo computer."><TextInput type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} required /></FormField>
                <FormField id="mn-end" label="Fine" required error={formError}><TextInput type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} required /></FormField>
              </div>
              <FormField id="mn-text" label="Testo aggiuntivo (facoltativo)" helper="Data e ora di inizio e di fine sono già nell'avviso.">
                <TextInput value={message} maxLength={1000} onChange={(e) => setMessage(e.target.value)} />
              </FormField>
              {late && <InlineMessage tone="error">Il preavviso è inferiore a 24 ore: per una manutenzione indifferibile serve l'autorizzazione della Banca.</InlineMessage>}
              <div className="flex flex-wrap items-center gap-3">
                <Button type="submit" size="sm">Pubblica</Button>
                {msg && <InlineMessage tone={msg.tone}>{msg.text}</InlineMessage>}
              </div>
            </form>
          </CardContent>
        </Card>
        <Card>
          <CardHeader title="Referenti da avvisare" description="Indirizzi e-mail indicati dalla Banca, uno per riga." />
          <CardContent>
            <div className="space-y-3 pt-4">
              <label htmlFor="mn-contacts" className="sr-only">Indirizzi e-mail dei referenti</label>
              <textarea id="mn-contacts" className="min-h-28 w-full rounded-md border border-input bg-background px-3 py-2 font-mono text-sm"
                value={contacts} onChange={(e) => setContacts(e.target.value)} disabled={!cfg} />
              <div className="flex items-center gap-3">
                <Button size="sm" variant="outline" onClick={saveContacts} disabled={!cfg}>Salva i referenti</Button>
                {contactsMsg && <InlineMessage tone={contactsMsg.ok ? "success" : "error"}>{contactsMsg.text}</InlineMessage>}
              </div>
            </div>
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title="Avvisi pubblicati" />
          {rows?.length ? (
            <DataTable caption="Avvisi di manutenzione" rows={rows} rowKey={(n) => String(n.id)} columns={[
              { key: "state", header: "Stato", cell: (n) => <StatusBadge variant={STATE_VARIANT[n.state]}>{n.state}</StatusBadge> },
              { key: "start", header: "Inizio", cell: (n) => dateTimeIt(n.starts_at) },
              { key: "end", header: "Fine", cell: (n) => dateTimeIt(n.ends_at) },
              { key: "adv", header: "Preavviso", cell: (n) => <span className={n.advance_hours < 24 ? "text-neg" : undefined}>{Math.max(0, Math.round(n.advance_hours))} ore</span> },
              { key: "mail", header: "E-mail", cell: (n) => (n.emailed_at ? `inviata a ${n.emailed_to}` : "non inviata") },
              { key: "by", header: "Pubblicato da", cell: (n) => n.created_by ?? "—" },
              { key: "act", header: "", align: "right", cell: (n) => (n.state === "programmato" || n.state === "in corso")
                ? <Button size="sm" variant="ghost" onClick={() => setToCancel(n)}>Annulla</Button> : null },
            ]} />
          ) : <CardContent><p className="pt-4 text-sm text-muted-foreground">{rows ? "Nessun avviso pubblicato." : "Caricamento…"}</p></CardContent>}
        </Card>
      </div>
      {toCancel && (
        <ConfirmDialog open title="Annullare l'avviso?" confirmLabel="Annulla l'avviso" cancelLabel="Indietro" danger
          onCancel={() => setToCancel(null)}
          onConfirm={async () => { await cancelNotice(toCancel.id); setToCancel(null); reload(); onChanged(); }}>
          <p>L'avviso del {dateTimeIt(toCancel.starts_at)} non sarà più mostrato agli utenti. I referenti già avvisati via e-mail non ricevono una rettifica automatica.</p>
        </ConfirmDialog>
      )}
    </div>
  );
}

import { useEffect, useState } from "react";
import { Download, Phone } from "lucide-react";
import { HelpdeskInfo, Manual, SupportRequest, createSupport, getHelpdesk, listManuals, listSupport, manualUrl } from "@/api";
import { useAuthContext } from "@/auth";
import { Button, Card, CardContent, CardHeader, DataTable, FormField, InlineMessage, NativeSelect, PageHeader, StatusBadge, TextInput } from "@/design-system";
import { dateTimeIt, expiryText } from "@/lib/service";
import { PasswordForm } from "./PasswordForm";

const KIND_LABEL = { assistenza: "Supporto all'uso", malfunzionamento: "Malfunzionamento" } as const;

/** Assistenza (tutti gli utenti): Help Desk con form online, numeri e orari (RNF-LIV-OBB-006), manuali
 *  utente del proprio profilo (RNF-DOC-OBB-001) e, per le utenze locali, cambio della password. */
export function SupportPage({ section }: { section?: string }) {
  const { me, refresh } = useAuthContext();
  const [info, setInfo] = useState<HelpdeskInfo | null>(null);
  const [manuals, setManuals] = useState<Manual[]>([]);
  const [mine, setMine] = useState<SupportRequest[]>([]);
  const [kind, setKind] = useState<SupportRequest["kind"]>("assistenza");
  const [lang, setLang] = useState<SupportRequest["lang"]>("it");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [sent, setSent] = useState<SupportRequest | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getHelpdesk().then(setInfo).catch(() => setInfo(null));
    listManuals().then(setManuals).catch(() => setManuals([]));
    listSupport().then(setMine).catch(() => setMine([]));
  }, []);

  const subjectError = subject !== "" && subject.trim().length < 3 ? "Scrivi almeno 3 caratteri." : null;
  const bodyError = body !== "" && body.trim().length < 10 ? "Descrivi la richiesta con almeno 10 caratteri." : null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await createSupport({ kind, lang, subject: subject.trim(), body: body.trim(), section });
      setSent(r);
      setMine((prev) => [r, ...prev]);
      setSubject(""); setBody("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const local = me?.user.source !== "bank";
  return (
    <div className="-m-6 min-h-full">
      <PageHeader band title="Assistenza" subtitle="Help Desk, manuali utente e richieste inviate" />
      <div className="grid gap-6 p-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title="Richiesta all'Help Desk" description="Per ricevere supporto sull'uso o segnalare un malfunzionamento. Ogni richiesta riceve un riferimento univoco." />
          <CardContent>
            <form onSubmit={submit} className="space-y-3 pt-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <FormField id="hd-kind" label="Tipo di richiesta" required>
                  <NativeSelect value={kind} onChange={(e) => setKind(e.target.value as SupportRequest["kind"])}>
                    <option value="assistenza">Supporto all'uso</option>
                    <option value="malfunzionamento">Segnalazione di un malfunzionamento</option>
                  </NativeSelect>
                </FormField>
                <FormField id="hd-lang" label="Lingua della risposta" required>
                  <NativeSelect value={lang} onChange={(e) => setLang(e.target.value as SupportRequest["lang"])}>
                    <option value="it">Italiano</option>
                    <option value="en">English</option>
                  </NativeSelect>
                </FormField>
              </div>
              <FormField id="hd-subject" label="Oggetto" required error={subjectError}>
                <TextInput value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} required />
              </FormField>
              <FormField id="hd-body" label="Descrizione" required error={bodyError}
                helper="Indica la pagina, l'ora, i filtri impostati e il messaggio comparso. Non inserire dati personali di terzi.">
                <textarea className="min-h-32 w-full rounded-md border border-input bg-background px-3 py-2 text-sm" maxLength={5000}
                  value={body} onChange={(e) => setBody(e.target.value)} required />
              </FormField>
              <div className="flex flex-wrap items-center gap-3">
                <Button type="submit" size="sm" disabled={busy || subject.trim().length < 3 || body.trim().length < 10}>Invia la richiesta</Button>
                {error && <InlineMessage tone="error">{error}</InlineMessage>}
              </div>
              {sent && (
                <InlineMessage tone="success" className="rounded-md border border-[hsl(var(--pos)/0.35)] bg-[hsl(var(--pos)/0.08)] p-3">
                  Richiesta registrata. Riferimento: <strong className="font-mono">{sent.reference}</strong> — citalo in ogni comunicazione con l'Help Desk.
                </InlineMessage>
              )}
            </form>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader title="Contatti dell'Help Desk" />
            <CardContent>
              <dl className="space-y-2 pt-4 text-sm">
                <Contact label="Numero verde (dall'Italia)" value={info?.tollfree} />
                <Contact label="Dall'estero" value={info?.international} />
                <div><dt className="text-xs text-muted-foreground">Orario di presidio</dt><dd>{info?.hours || "—"}</dd></div>
                <div><dt className="text-xs text-muted-foreground">Lingue</dt><dd>{info?.languages || "—"}</dd></div>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader title="Manuali utente" description="In PDF, sempre aggiornati alla versione in uso." />
            <CardContent>
              <ul className="space-y-2 pt-4 text-sm">
                {manuals.map((m) => (
                  <li key={m.key}>
                    <a href={manualUrl(m.key)} download={m.filename} className="inline-flex items-center gap-2 text-primary hover:underline">
                      <Download className="h-4 w-4" aria-hidden="true" /> {m.title} (PDF)
                    </a>
                  </li>
                ))}
                {!manuals.length && <li className="text-muted-foreground">Nessun manuale disponibile.</li>}
              </ul>
            </CardContent>
          </Card>
        </div>

        <Card className="lg:col-span-2">
          <CardHeader title="Le mie richieste" />
          {mine.length ? (
            <DataTable caption="Richieste inviate all'Help Desk" rows={mine} rowKey={(r) => r.reference} columns={[
              { key: "ref", header: "Riferimento", cell: (r) => <span className="font-mono">{r.reference}</span> },
              { key: "when", header: "Inviata", cell: (r) => (r.created_at ? dateTimeIt(r.created_at) : "—") },
              { key: "kind", header: "Tipo", cell: (r) => <StatusBadge variant={r.kind === "malfunzionamento" ? "warning" : "info"}>{KIND_LABEL[r.kind]}</StatusBadge> },
              { key: "subject", header: "Oggetto", cell: (r) => r.subject },
            ]} />
          ) : <CardContent><p className="pt-4 text-sm text-muted-foreground">Nessuna richiesta inviata.</p></CardContent>}
        </Card>

        {local && me?.password?.rules?.strict && (
          <Card className="lg:col-span-2">
            <CardHeader title="Password" description={me.password.days_left != null ? expiryText(me.password) : undefined} />
            <CardContent><div className="pt-4"><PasswordForm rules={me.password.rules} onChanged={refresh} /></div></CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

function Contact({ label, value }: { label: string; value?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-2 font-medium">
        <Phone className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
        {value ? <a href={`tel:${value.replace(/[^\d+]/g, "")}`} className="hover:underline">{value}</a> : <span className="font-normal text-muted-foreground">Non ancora comunicato</span>}
      </dd>
    </div>
  );
}

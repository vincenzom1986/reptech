import { useEffect, useState } from "react";
import { MailSecurity, MailSettings, MailSettingsIn, getMailSettings, saveMailSettings, sendTestMail } from "@/api";
import { Button, Card, CardContent, CardHeader, FormField, InlineMessage, NativeSelect, PageHeader, StatusBadge, TextInput } from "@/design-system";

export const DEFAULT_FROM_NAME = "EY RepTech";
export type MailForm = Omit<MailSettingsIn, "password" | "clear_password">;

export const EMPTY_FORM: MailForm = {
  enabled: false, host: "", port: 587, security: "starttls", username: "", from_address: "", from_name: DEFAULT_FROM_NAME,
};

const SECURITY_LABEL: Record<MailSecurity, string> = {
  starttls: "STARTTLS (di solito porta 587)", ssl: "SSL/TLS (di solito porta 465)", none: "Nessuna (sconsigliata)",
};
const SOURCE_LABEL: Record<MailSettings["source"], string> = {
  interfaccia: "Si usa la configurazione di questa pagina",
  ambiente: "Si usa il server indicato nelle variabili d'ambiente dell'installazione",
  console: "Nessun server: le e-mail finiscono solo nel log, non vengono spedite",
  nessuna: "Nessun server configurato: le e-mail non partono",
};

/** «Usa Gmail»: server, porta e sicurezza di Gmail; il mittente è l'account stesso. Il nome del mittente resta. */
export function gmailPreset(f: MailForm): MailForm {
  return { ...f, enabled: true, host: "smtp.gmail.com", port: 587, security: "starttls", from_address: f.username || f.from_address };
}

/** Body del PUT: password vuota = resta quella salvata; «cancella» la toglie esplicitamente. */
export function toPayload(f: MailForm, password: string, clearPassword: boolean): MailSettingsIn {
  const body: MailSettingsIn = { ...f, port: Number(f.port), from_name: f.from_name.trim() || DEFAULT_FROM_NAME };
  if (clearPassword) body.clear_password = true;
  else if (password) body.password = password;
  return body;
}

export async function submitMail(f: MailForm, password: string, clearPassword: boolean): Promise<MailSettings> {
  return saveMailSettings(toPayload(f, password, clearPassword));
}

/** Modifiche nel modulo non ancora salvate (la prova usa sempre la configurazione salvata). */
export function isDirty(f: MailForm | null, s: MailSettings | null, password: string, clearPassword: boolean): boolean {
  if (!f || !s) return false;
  const saved = formOf(s);
  return password !== "" || clearPassword || (Object.keys(saved) as (keyof MailForm)[]).some((k) => String(f[k]) !== String(saved[k]));
}

export function formOf(s: MailSettings): MailForm {
  const { enabled, host, port, security, username, from_address, from_name } = s;
  return { enabled, host, port, security, username, from_address, from_name: from_name || DEFAULT_FROM_NAME };
}

type Msg = { ok: boolean; text: string } | null;

export interface MailFormViewProps {
  form: MailForm | null;
  settings: MailSettings | null;
  password: string;
  clearPassword: boolean;
  testTo: string;
  saveMsg: Msg;
  testMsg: Msg;
  busy?: boolean;
  onChange: (f: MailForm) => void;
  onPassword: (v: string) => void;
  onClearPassword: (v: boolean) => void;
  onGmail: () => void;
  onSave: (e: React.FormEvent) => void;
  onTestTo: (v: string) => void;
  onTest: () => void;
}

export function MailFormView(p: MailFormViewProps) {
  const f = p.form;
  const set = <K extends keyof MailForm>(k: K, v: MailForm[K]) => f && p.onChange({ ...f, [k]: v });
  const disabled = !f;
  return (
    <div className="space-y-6 p-6">
      <Card>
        <CardHeader title="Server SMTP" description="Da qui partono inviti, reset delle password, avvisi di manutenzione e richieste all'Help Desk." />
        <CardContent>
          {p.settings && (
            <p className="pt-2 text-sm">
              <StatusBadge variant={p.settings.source === "interfaccia" || p.settings.source === "ambiente" ? "success" : "warning"}>{SOURCE_LABEL[p.settings.source]}</StatusBadge>
            </p>
          )}
          {p.settings && !p.settings.enabled && (
            <div className="pt-2">
              <InlineMessage tone="error">
                La configurazione di questa pagina non è attiva: spunta «Usa questa configurazione» e salva, altrimenti
                {p.settings.env_configured ? " si usa il server delle variabili d'ambiente dell'installazione." : " le e-mail non partono."}
              </InlineMessage>
            </div>
          )}
          <div className="mt-3 max-w-2xl rounded-md border border-border p-3 text-sm text-muted-foreground">
            <p>
              <strong>Gmail:</strong> attiva la verifica in due passaggi sull'account e crea una password per le app su{" "}
              <a className="text-primary underline" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">
                myaccount.google.com/apppasswords
              </a>
              ; incollala qui al posto della password dell'account. Il mittente deve coincidere con l'account Gmail.
            </p>
          </div>
          <form onSubmit={p.onSave} className="max-w-2xl pt-2">
            <div className="py-2">
              <Button type="button" size="sm" variant="outline" onClick={p.onGmail} disabled={disabled}>Usa Gmail</Button>
            </div>
            <FormField id="mail-enabled" label="Usa questa configurazione" inline
              helper="Spenta: si usano le variabili d'ambiente dell'installazione, se presenti, altrimenti nessun invio.">
              <input type="checkbox" className="h-4 w-4" checked={f?.enabled ?? false} disabled={disabled}
                onChange={(e) => set("enabled", e.target.checked)} />
            </FormField>
            <FormField id="mail-host" label="Server SMTP" inline>
              <TextInput value={f?.host ?? ""} disabled={disabled} placeholder="smtp.gmail.com" onChange={(e) => set("host", e.target.value)} />
            </FormField>
            <FormField id="mail-port" label="Porta" inline>
              <TextInput type="number" min={1} max={65535} value={f?.port ?? 587} disabled={disabled}
                onChange={(e) => set("port", Number(e.target.value))} />
            </FormField>
            <FormField id="mail-security" label="Sicurezza della connessione" inline>
              <NativeSelect value={f?.security ?? "starttls"} disabled={disabled} onChange={(e) => set("security", e.target.value as MailSecurity)}>
                {(Object.keys(SECURITY_LABEL) as MailSecurity[]).map((k) => <option key={k} value={k}>{SECURITY_LABEL[k]}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="mail-user" label="Utente" inline helper="Per Gmail: l'indirizzo completo dell'account.">
              <TextInput value={f?.username ?? ""} disabled={disabled} autoComplete="off" onChange={(e) => set("username", e.target.value)} />
            </FormField>
            <FormField id="mail-password" label="Password" inline
              helper={p.settings?.password_set ? "Impostata. Lascia vuoto per non cambiarla." : "Non impostata."}>
              <TextInput type="password" value={p.password} disabled={disabled || p.clearPassword} autoComplete="new-password"
                placeholder={p.settings?.password_set ? "•••••••• (impostata)" : ""} onChange={(e) => p.onPassword(e.target.value)} />
            </FormField>
            {p.settings?.password_set && (
              <label className="flex items-center gap-2 pb-2 text-sm">
                <input type="checkbox" checked={p.clearPassword} onChange={(e) => p.onClearPassword(e.target.checked)} />
                Cancella la password salvata
              </label>
            )}
            <FormField id="mail-from" label="Mittente (From)" inline helper="Indirizzo da cui partono le e-mail; per Gmail lo stesso dell'utente.">
              <TextInput type="email" value={f?.from_address ?? ""} disabled={disabled} onChange={(e) => set("from_address", e.target.value)} />
            </FormField>
            <FormField id="mail-from-name" label="Nome del mittente" inline helper="Nome visualizzato dai destinatari.">
              <TextInput value={f?.from_name ?? DEFAULT_FROM_NAME} maxLength={100} disabled={disabled} onChange={(e) => set("from_name", e.target.value)} />
            </FormField>
            <div className="flex items-center gap-3 pt-2">
              <Button type="submit" size="sm" disabled={disabled || p.busy}>Salva</Button>
              {p.saveMsg && <InlineMessage tone={p.saveMsg.ok ? "success" : "error"}>{p.saveMsg.text}</InlineMessage>}
            </div>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader title="E-mail di prova" description="Invia un messaggio per verificare che arrivi. Se il modulo ha modifiche non salvate, prima le salva." />
        <CardContent>
          <div className="max-w-2xl pt-2">
            <FormField id="mail-test-to" label="Destinatario" inline>
              <TextInput type="email" value={p.testTo} onChange={(e) => p.onTestTo(e.target.value)} />
            </FormField>
            <div className="flex items-center gap-3 pt-2">
              <Button type="button" size="sm" variant="outline" disabled={!p.testTo || p.busy} onClick={p.onTest}>Invia e-mail di prova</Button>
              {p.testMsg && <InlineMessage tone={p.testMsg.ok ? "success" : "error"}>{p.testMsg.text}</InlineMessage>}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

/** Amministrazione › Posta in uscita: server SMTP dell'organizzazione (solo Supervisor). */
export function MailAdmin() {
  const [settings, setSettings] = useState<MailSettings | null>(null);
  const [form, setForm] = useState<MailForm | null>(null);
  const [password, setPassword] = useState("");
  const [clearPassword, setClearPassword] = useState(false);
  const [testTo, setTestTo] = useState("");
  const [saveMsg, setSaveMsg] = useState<Msg>(null);
  const [testMsg, setTestMsg] = useState<Msg>(null);
  const [busy, setBusy] = useState(false);

  function load(s: MailSettings) {
    setSettings(s);
    setForm(formOf(s));
    setPassword("");
    setClearPassword(false);
  }

  useEffect(() => {
    getMailSettings().then(load).catch((e) => { setForm({ ...EMPTY_FORM }); setSaveMsg({ ok: false, text: e.message }); });
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!form) return;
    setBusy(true);
    try {
      load(await submitMail(form, password, clearPassword));
      setSaveMsg({ ok: true, text: "Impostazioni salvate." });
    } catch (err) {
      setSaveMsg({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function test() {
    setBusy(true);
    setTestMsg(null);
    try {
      if (form && isDirty(form, settings, password, clearPassword)) {   // la prova usa la configurazione salvata
        load(await submitMail(form, password, clearPassword));
        setSaveMsg({ ok: true, text: "Impostazioni salvate prima della prova." });
      }
      const r = await sendTestMail(testTo.trim());
      setTestMsg({ ok: r.ok, text: r.message });
    } catch (err) {
      setTestMsg({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="-m-6 min-h-full">
      <PageHeader band title="Posta in uscita" subtitle="Server SMTP con cui l'applicazione invia le e-mail" />
      <MailFormView form={form} settings={settings} password={password} clearPassword={clearPassword} testTo={testTo}
        saveMsg={saveMsg} testMsg={testMsg} busy={busy}
        onChange={setForm} onPassword={setPassword} onClearPassword={setClearPassword}
        onGmail={() => form && setForm(gmailPreset(form))} onSave={save} onTestTo={setTestTo} onTest={test} />
    </div>
  );
}

import { useEffect, useState } from "react";
import { getHelp, getHelpIndex, HelpIndexRow, HelpSection, resetHelp, saveHelp } from "@/api";
import { Button } from "@/components/ui/button";
import { Panel } from "../widgets";

const AUDIENCES: { id: "tutti" | "utente" | "supervisor"; label: string }[] = [
  { id: "tutti", label: "Tutti gli utenti" },
  { id: "utente", label: "Solo RepTech User" },
  { id: "supervisor", label: "Solo RepTech Supervisor" },
];

/** Modifica dei testi dell'help online (RNF-ACC-OBB-003), per sezione e pubblico. */
export function HelpEditor({ initialSection }: { initialSection?: string }) {
  const [index, setIndex] = useState<HelpIndexRow[]>([]);
  const [section, setSection] = useState(initialSection ?? "rt-home");
  const [data, setData] = useState<HelpSection | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { getHelpIndex().then(setIndex).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    setData(null);
    getHelp(section).then(setData).catch((e) => setError(e.message));
  }, [section]);

  return (
    <Panel title="Help online" hint="Testi mostrati dal pulsante «Aiuto» in alto. Formato: paragrafi separati da una riga vuota; le righe che iniziano con «- » diventano elenchi puntati.">
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        <label htmlFor="help-section">Sezione</label>
        <select id="help-section" className="h-8 rounded-md border bg-background px-2" value={section}
          onChange={(e) => setSection(e.target.value)}>
          {index.map((r) => <option key={r.section} value={r.section}>{r.label}{r.entries ? "" : " (nessun testo)"}</option>)}
        </select>
      </div>
      {error && <p role="alert" className="mb-2 text-sm text-destructive">{error}</p>}
      {!data && <p className="text-sm text-muted-foreground">Caricamento…</p>}
      {data && (
        <div className="space-y-4">
          {AUDIENCES.map((a) => (
            <AudienceEditor key={`${section}-${a.id}`} section={section} audience={a.id} label={a.label}
              entry={data.entries.find((e) => e.audience === a.id)} onSaved={(d) => { setData(d); setError(null); }} />
          ))}
        </div>
      )}
    </Panel>
  );
}

function AudienceEditor({ section, audience, label, entry, onSaved }: {
  section: string; audience: string; label: string;
  entry?: HelpSection["entries"][number]; onSaved: (d: HelpSection) => void;
}) {
  const [title, setTitle] = useState(entry?.title ?? "");
  const [body, setBody] = useState(entry?.body ?? "");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { setTitle(entry?.title ?? ""); setBody(entry?.body ?? ""); }, [entry?.title, entry?.body]);
  const id = `help-${section}-${audience}`;

  async function run(fn: () => Promise<HelpSection>, ok: string) {
    setBusy(true); setMsg(null);
    try { onSaved(await fn()); setMsg({ ok: true, text: ok }); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); }
    finally { setBusy(false); }
  }
  const save = () => {
    if (!title.trim() || !body.trim()) { setMsg({ ok: false, text: "Titolo e testo sono obbligatori." }); return; }
    run(() => saveHelp(section, audience, title, body), "Testo salvato.");
  };

  return (
    <fieldset className="rounded-md border border-border p-3">
      <legend className="px-1 text-sm font-medium">{label}
        <span className="ml-2 text-xs font-normal text-muted-foreground">
          {entry ? (entry.customized ? `personalizzato${entry.updated_by ? ` da ${entry.updated_by}` : ""}` : "testo predefinito") : "nessun testo"}
        </span>
      </legend>
      <div className="space-y-2 text-sm">
        <div>
          <label htmlFor={`${id}-t`} className="text-xs text-muted-foreground">Titolo</label>
          <input id={`${id}-t`} className="h-8 w-full rounded-md border bg-background px-2" maxLength={120}
            value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <label htmlFor={`${id}-b`} className="text-xs text-muted-foreground">Testo</label>
          <textarea id={`${id}-b`} className="min-h-28 w-full rounded-md border bg-background p-2" maxLength={10000}
            value={body} onChange={(e) => setBody(e.target.value)} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={save} disabled={busy}>Salva</Button>
          {entry?.customized && (
            <Button size="sm" variant="outline" disabled={busy}
              onClick={() => run(() => resetHelp(section, audience), entry.has_default ? "Ripristinato il testo predefinito." : "Testo rimosso.")}>
              {entry.has_default ? "Ripristina predefinito" : "Rimuovi"}
            </Button>
          )}
          {msg && <span role={msg.ok ? "status" : "alert"} className={msg.ok ? "text-xs text-pos" : "text-xs text-destructive"}>{msg.text}</span>}
        </div>
      </div>
    </fieldset>
  );
}

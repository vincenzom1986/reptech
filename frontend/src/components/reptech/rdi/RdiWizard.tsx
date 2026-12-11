import { useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, ArrowRight, Eye, Play } from "lucide-react";
import { RdiColumns, RdiField, RdiPreview, RdiSettingsResponse, RdiTablePreview, RdiValues, getRdiSettings, previewRdi, startRdiRun } from "@/api";
import { Button } from "@/components/ui/button";
import { FileInput } from "@/components/ui/file-input";
import { Panel } from "../widgets";
import { FieldControl } from "./RdiConfig";

const ACCEPT_TABLE = ".csv,.tsv,.txt,.xlsx,.json";
const RUN_KEYS = ["sentiment_engine", "topic_engine", "llm_model", "llm_topic_names", "embedding_model"];
const ROLE_LABEL: Record<string, string> = { id: "Identificativo", text: "Testo", sentiment: "Sentiment", topic: "Topic" };
const STEPS = ["File", "Anteprima", "Opzioni e avvio"];

function Steps({ step }: { step: number }) {
  return (
    <ol className="flex flex-wrap gap-2 text-xs" aria-label="Passi">
      {STEPS.map((s, i) => (
        <li key={s} aria-current={i === step ? "step" : undefined}
          className={`rounded-full border px-2 py-0.5 ${i === step ? "border-primary bg-primary text-primary-foreground" : i < step ? "border-primary text-primary" : "text-muted-foreground"}`}>
          {i + 1}. {s}
        </li>
      ))}
    </ol>
  );
}

function Warnings({ items, total }: { items: string[]; total: number }) {
  const [all, setAll] = useState(false);
  if (!total) return <p className="text-xs text-emerald-700">Nessuna anomalia.</p>;
  const shown = all ? items : items.slice(0, 5);
  return (
    <div className="text-xs text-amber-800">
      <p className="flex items-center gap-1 font-medium"><AlertTriangle className="h-3.5 w-3.5" /> {total} anomalie (segnalate, non corrette)</p>
      <ul className="ml-5 list-disc">{shown.map((w, i) => <li key={i}>{w}</li>)}</ul>
      {items.length > 5 && <button type="button" className="underline" onClick={() => setAll((x) => !x)}>{all ? "Meno" : `Tutte (${items.length}${total > items.length ? ` di ${total}` : ""})`}</button>}
    </div>
  );
}

function TableCard({ title, t, roles, cols, onCol }: {
  title: string; t: RdiTablePreview; roles: string[]; cols: RdiColumns; onCol: (role: string, col: string | null) => void;
}) {
  return (
    <div className="space-y-2 rounded-md border p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="font-medium">{title}: {t.name}</h4>
        <span className="text-xs text-muted-foreground">{t.righe} righe · {t.formato}{t.separatore ? ` · separatore «${t.separatore === "\t" ? "tab" : t.separatore}»` : ""}{t.codifica ? ` · ${t.codifica}` : ""}</span>
      </div>
      <div className="flex flex-wrap gap-3">
        {roles.map((role) => (
          <label key={role} className="flex items-center gap-1 text-xs text-muted-foreground">
            {ROLE_LABEL[role]}
            <select className="h-7 rounded-md border bg-background px-1 text-sm text-foreground" value={cols[role] ?? ""}
              onChange={(e) => onCol(role, e.target.value || null)}>
              <option value="">— nessuna —</option>
              {t.intestazione.map((h) => <option key={h} value={h}>{h}</option>)}
            </select>
          </label>
        ))}
      </div>
      {t.sentiment && <p className="text-xs">Sentiment: {Object.entries(t.sentiment).map(([k, v]) => `${k} ${v}`).join(" · ")}</p>}
      {t.topic_piu_frequenti && t.topic_piu_frequenti.length > 0 && (
        <p className="text-xs">Topic più frequenti: {t.topic_piu_frequenti.map(([k, v]) => `${k} (${v})`).join(", ")} · senza topic: {t.senza_topic}</p>
      )}
      <Warnings items={t.avvisi} total={t.avvisi_totali} />
      <table className="w-full table-fixed text-xs">
        <thead className="text-left text-muted-foreground"><tr><th className="w-20 font-medium">id</th><th className="font-medium">testo</th>
          {roles.includes("sentiment") && <th className="w-20 font-medium">sentiment</th>}{roles.includes("topic") && <th className="w-48 font-medium">topic</th>}</tr></thead>
        <tbody className="divide-y">
          {t.esempi.map((r) => (
            <tr key={r.id}><td className="truncate py-0.5">{r.id}</td><td className="truncate" title={r.testo}>{r.testo}</td>
              {roles.includes("sentiment") && <td>{r.sentiment ?? "—"}</td>}
              {roles.includes("topic") && <td className="truncate">{r.topic === null ? "—" : r.topic.join(" | ") || '""'}</td>}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Nuova valutazione: carica i tre file della prova, controlla cosa viene letto, scegli i motori, avvia. */
export function RdiWizard({ onStarted }: { onStarted: (runId: number) => void }) {
  const [step, setStep] = useState(0);
  const [train, setTrain] = useState<File | null>(null);
  const [test, setTest] = useState<File | null>(null);
  const [tax, setTax] = useState<File | null>(null);
  const [golden, setGolden] = useState<File | null>(null);
  const [label, setLabel] = useState("");
  const [prev, setPrev] = useState<RdiPreview | null>(null);
  const [trainCols, setTrainCols] = useState<RdiColumns>({});
  const [testCols, setTestCols] = useState<RdiColumns>({});
  const [colsTouched, setColsTouched] = useState(false);
  const [settings, setSettings] = useState<RdiSettingsResponse | null>(null);
  const [opts, setOpts] = useState<RdiValues>({});
  const [realData, setRealData] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    getRdiSettings().then((s) => { setSettings(s); setOpts(Object.fromEntries(RUN_KEYS.map((k) => [k, s.values[k]]))); })
      .catch((e) => setErr(String(e.message ?? e)));
  }, []);

  const files = train && test && tax ? { train, test, taxonomy: tax } : null;
  const loadPreview = (useCols: boolean) => {
    if (!files) return;
    setBusy(true); setErr(null);
    previewRdi(files, useCols ? trainCols : undefined, useCols ? testCols : undefined)
      .then((p) => {
        setPrev(p);
        if (!useCols) { setTrainCols(p.train?.colonne ?? {}); setTestCols(p.test?.colonne ?? {}); setColsTouched(false); }
        setStep(1);
      })
      .catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  const start = () => {
    if (!files) return;
    setBusy(true); setErr(null);
    const overrides: Record<string, unknown> = { ...opts };
    if (realData) overrides.dati_reali = true;
    if (colsTouched) { overrides.train_columns = trainCols; overrides.test_columns = { id: testCols.id, text: testCols.text }; }
    startRdiRun({ ...files, golden }, overrides, label || undefined).then((r) => onStarted(r.id))
      .catch((e) => setErr(String(e.message ?? e))).finally(() => setBusy(false));
  };
  const runFields: RdiField[] = settings ? RUN_KEYS.map((k) => settings.schema.find((f) => f.key === k)!).filter(Boolean) : [];

  return (
    <Panel title="Nuova valutazione su dataset"
      hint="Training etichettato, test (id e testo) e tassonomia JSON: si producono i tre CSV di consegna, validati secondo il §7, e il documento metodologico. I file restano nel sistema finché non elimini il giro.">
      <div className="space-y-4 text-sm">
        <Steps step={step} />

        {step === 0 && (
          <div className="space-y-3">
            <div className="grid gap-2">
              <div className="flex flex-wrap items-center gap-2"><span className="w-36 font-medium">Training set</span><FileInput accept={ACCEPT_TABLE} label="Training set" file={train} onFile={setTrain} /></div>
              <div className="flex flex-wrap items-center gap-2"><span className="w-36 font-medium">Test set</span><FileInput accept={ACCEPT_TABLE} label="Test set" file={test} onFile={setTest} /></div>
              <div className="flex flex-wrap items-center gap-2"><span className="w-36 font-medium">Tassonomia (JSON)</span><FileInput accept=".json" label="Tassonomia" file={tax} onFile={setTax} /></div>
              <div className="flex flex-wrap items-center gap-2"><span className="w-36 font-medium">Golden (facoltativo)</span><FileInput accept={ACCEPT_TABLE} label="Golden" file={golden} onFile={setGolden} />
                <span className="text-xs text-muted-foreground">Solo prove interne: id, sentiment e topic attesi sul test. Il giorno della prova non c'è.</span></div>
              <label className="flex flex-wrap items-center gap-2"><span className="w-36 font-medium">Etichetta (facoltativa)</span>
                <input className="h-8 w-72 rounded-md border bg-background px-2" value={label} placeholder="es. Prova RDI 17/12" onChange={(e) => setLabel(e.target.value)} /></label>
            </div>
            <p className="text-xs text-muted-foreground">CSV (separatore ; , o tab, qualunque codifica), Excel o JSON. Le colonne si riconoscono da sole; nel passo successivo si possono correggere.</p>
            <Button size="sm" className="h-8 gap-1" disabled={!files || busy} onClick={() => loadPreview(false)}><Eye className="h-3.5 w-3.5" /> {busy ? "Lettura…" : "Anteprima"}</Button>
          </div>
        )}

        {step === 1 && prev && (
          <div className="space-y-3">
            {prev.errors.length > 0 && (
              <div className="rounded-md border border-destructive/40 bg-destructive/5 p-2 text-destructive" role="alert">
                {prev.errors.map((e, i) => <p key={i}>{e}</p>)}
              </div>
            )}
            {prev.taxonomy && (
              <div className="rounded-md border p-3">
                <h4 className="font-medium">Tassonomia: {prev.taxonomy.name}</h4>
                <p className="text-xs">{prev.taxonomy.topic} topic ({prev.taxonomy.macro_topic} macro-topic, {prev.taxonomy.specificazioni} specificazioni) · {prev.taxonomy.con_propagazione} con propagazione · profondità {prev.taxonomy.profondita_max}</p>
                {prev.taxonomy.avvisi.length > 0 && <Warnings items={prev.taxonomy.avvisi} total={prev.taxonomy.avvisi.length} />}
                <details className="mt-1 text-xs"><summary className="cursor-pointer text-muted-foreground">Elenco dei topic</summary>
                  <ul className="mt-1 columns-1 md:columns-2">{prev.taxonomy.nodi.map((n) => (
                    <li key={n.nome}>{n.padre ? `↳ ${n.nome} (di ${n.padre}${n.propagazione ? ", propaga" : ""})` : <b>{n.nome}</b>}</li>))}</ul>
                </details>
              </div>
            )}
            {prev.train && <TableCard title="Training" t={prev.train} roles={["id", "text", "sentiment", "topic"]} cols={trainCols}
              onCol={(r, c) => { setTrainCols((x) => ({ ...x, [r]: c })); setColsTouched(true); }} />}
            {prev.test && <TableCard title="Test" t={prev.test} roles={["id", "text"]} cols={testCols}
              onCol={(r, c) => { setTestCols((x) => ({ ...x, [r]: c })); setColsTouched(true); }} />}
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => setStep(0)}><ArrowLeft className="h-3.5 w-3.5" /> File</Button>
              {colsTouched && <Button size="sm" variant="outline" className="h-8 gap-1" disabled={busy} onClick={() => loadPreview(true)}><Eye className="h-3.5 w-3.5" /> Rileggi con queste colonne</Button>}
              <Button size="sm" className="h-8 gap-1" disabled={!prev.ok || busy} onClick={() => setStep(2)}>Avanti <ArrowRight className="h-3.5 w-3.5" /></Button>
            </div>
          </div>
        )}

        {step === 2 && settings && (
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">Valori presi dalla configurazione in uso (Impostazioni › Intelligenza artificiale); le modifiche qui valgono solo per questo giro.</p>
            <div className="divide-y rounded-md border px-3">
              {runFields.map((f) => (
                <div key={f.key} className="grid gap-1 py-2 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] md:gap-4">
                  <div><label htmlFor={`rdi-${f.key}`} className="font-medium">{f.label}</label><p className="text-xs text-muted-foreground">{f.description}</p></div>
                  <div className="flex items-center"><FieldControl f={f} value={opts[f.key]} models={settings.models} onChange={(v) => setOpts((x) => ({ ...x, [f.key]: v }))} /></div>
                </div>
              ))}
            </div>
            <div className="rounded-md border px-3 py-2">
              <div className="flex items-center gap-2">
                <input id="rdi-dati-reali" type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={realData}
                  aria-describedby="rdi-dati-reali-help" onChange={(e) => setRealData(e.target.checked)} />
                <label htmlFor="rdi-dati-reali" className="font-medium">Dati reali (materiale della Banca d'Italia)</label>
              </div>
              <p id="rdi-dati-reali-help" className="ml-6 text-xs text-muted-foreground">Blocca i deployment Global o non dichiarati</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" className="h-8 gap-1" onClick={() => setStep(1)}><ArrowLeft className="h-3.5 w-3.5" /> Anteprima</Button>
              <Button size="sm" className="h-8 gap-1" disabled={busy} onClick={start}><Play className="h-3.5 w-3.5" /> {busy ? "Avvio…" : "Avvia la valutazione"}</Button>
            </div>
          </div>
        )}
        {err && <p className="text-neg" role="alert">{err.startsWith("Giro con dati reali bloccato") ? err : `Errore: ${err}`}</p>}
      </div>
    </Panel>
  );
}

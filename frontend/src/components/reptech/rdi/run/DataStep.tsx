import { Fragment, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import type { RdiColumns, RdiPreview, RdiRun, RdiSettingsResponse, RdiSyntheticParams, RdiTablePreview, RdiValues } from "@/api";
import { Button, Card, CardContent, CardHeader, EmptyState, InlineMessage, NativeSelect, TableSkeleton, TextInput,
  typography } from "@/design-system";
import { FileInput } from "@/components/ui/file-input";
import { FieldControl } from "../RdiConfig";
import { type DataSource, type Draft, RUN_KEYS, changeOption, distribution } from "./draft";
import { cn } from "@/lib/utils";
import { DataViewer } from "./DataViewer";
import { SyntheticCard } from "./Synthetic";

const ACCEPT_TABLE = ".csv,.tsv,.txt,.xlsx,.json";
const ROLE_LABEL: Record<string, string> = { id: "Identificativo", text: "Testo", sentiment: "Sentiment", topic: "Topic" };

export function FileSlot({ label, accept, file, onFile, info }: {
  label: string; accept: string; file: File | null; onFile: (f: File | null) => void; info?: string | null;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border px-4 py-3">
      <div className="min-w-0">
        <div className={typography.subheading}>
          {file && <span className="mr-1 text-pos" aria-hidden="true">✓</span>}{label}{file && <span className="sr-only"> (caricato)</span>}
        </div>
        <div className={typography.caption} aria-live="polite">{file ? info ?? file.name : "Nessun file"}</div>
      </div>
      <FileInput accept={accept} label={label} file={file} onFile={onFile} showName={false}
        buttonLabel={file ? "Sostituisci file" : "Scegli file"} />
    </div>
  );
}

function ColumnSelects({ t, roles, cols, onCol }: { t: RdiTablePreview; roles: string[]; cols: RdiColumns; onCol: (role: string, col: string | null) => void }) {
  return (
    <div className="grid gap-3 sm:grid-cols-4">
      {roles.map((role) => (
        <label key={role} className="space-y-1">
          <span className={typography.label}>{ROLE_LABEL[role]}</span>
          <NativeSelect value={cols[role] ?? ""} onChange={(e) => onCol(role, e.target.value || null)}>
            <option value="">— nessuna —</option>
            {t.intestazione.map((h) => <option key={h} value={h}>{h}</option>)}
          </NativeSelect>
        </label>
      ))}
    </div>
  );
}

export function PreviewCard({ title, t, roles, cols, onCol }: {
  title: string; t: RdiTablePreview; roles: string[]; cols: RdiColumns; onCol: (role: string, col: string | null) => void;
}) {
  const sep = t.separatore ? ` · separatore «${t.separatore === "\t" ? "tab" : t.separatore}»` : "";
  return (
    <Card>
      <CardHeader title={`Anteprima: ${title.toLowerCase()}`} description={`${t.righe} righe · ${t.formato}${sep}${t.codifica ? ` · ${t.codifica}` : ""}`} />
      <CardContent className="space-y-3 py-4">
        <ColumnSelects t={t} roles={roles} cols={cols} onCol={onCol} />
        {t.avvisi_totali > 0 && (
          <p className="flex items-center gap-1 text-xs text-warn"><AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            {`${t.avvisi_totali} anomalie (segnalate, non corrette): ${t.avvisi.slice(0, 3).join("; ")}`}</p>
        )}
        <table className="w-full table-fixed text-xs">
          <caption className="sr-only">{`Prime ${Math.min(6, t.esempi.length)} righe: ${title.toLowerCase()}`}</caption>
          <thead className={typography.label}><tr><th scope="col" className="w-20 text-left">id</th><th scope="col" className="text-left">testo</th>
            {roles.includes("sentiment") && <th scope="col" className="w-20 text-left">sentiment</th>}
            {roles.includes("topic") && <th scope="col" className="w-48 text-left">topic</th>}</tr></thead>
          <tbody className="divide-y">
            {t.esempi.slice(0, 6).map((r, i) => (
              <tr key={`${i}-${r.id}`}><td className="truncate py-1">{r.id}</td><td className="truncate" title={r.testo}>{r.testo}</td>
                {roles.includes("sentiment") && <td>{r.sentiment ?? "—"}</td>}
                {roles.includes("topic") && <td className="truncate">{r.topic === null ? "—" : r.topic.join(" | ") || '""'}</td>}</tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}

export function RunConfigCard({ settings, values, onChange, confirmed, onConfirm }: {
  settings: RdiSettingsResponse | null; values: RdiValues; onChange: (k: string, v: string | number | boolean) => void;
  confirmed: boolean; onConfirm: () => void;
}) {
  const changed = !!settings && RUN_KEYS.some((k) => values[k] !== settings.values[k]);
  const fields = settings ? RUN_KEYS.flatMap((k) => settings.schema.filter((f) => f.key === k)) : [];
  return (
    <Card>
      <CardHeader title="Configurazione del giro" description="Dal profilo attivo (Modelli AI); le modifiche valgono solo per questo giro" />
      <CardContent className="space-y-3 py-4">
        {!settings ? <TableSkeleton rows={4} label="Caricamento della configurazione" /> : fields.map((f) => {
          const id = `rdi-${f.key}`;
          const help = f.description ? `${id}-help` : undefined;
          return (
            <div key={f.key} className="space-y-1">
              {f.type === "bool" ? (
                <div className="flex items-center gap-2">
                  <input id={id} type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={Boolean(values[f.key])}
                    aria-describedby={help} onChange={(e) => onChange(f.key, e.target.checked)} />
                  <label htmlFor={id} className="text-sm font-medium">{f.label}</label>
                </div>
              ) : <>
                <label htmlFor={id} className="text-sm font-medium">{f.label}</label>
                <FieldControl f={f} value={values[f.key]} models={settings.models} describedBy={help} onChange={(v) => onChange(f.key, v)} />
              </>}
              {help && <p id={help} className={typography.caption}>{f.description}</p>}
            </div>
          );
        })}
        {settings && (
          <div className="flex flex-wrap items-center gap-3 border-t pt-3" aria-live="polite">
            {confirmed ? <p className="text-sm font-medium text-pos">✓ Configurazione confermata <span className={typography.caption}>(se cambi un valore va confermata di nuovo)</span></p> : <>
              <Button size="sm" onClick={onConfirm}>Conferma la configurazione</Button>
              <p className={typography.caption}>{changed ? "Valori modificati per questo giro: confermali per poter avviare il giro"
                : "Valori predefiniti del profilo attivo: confermali per poter avviare il giro"}</p>
            </>}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function RealDataCard({ checked, onChange }: { checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <Card><CardContent className="space-y-1 py-4">
      <div className="flex items-center gap-2">
        <input id="rdi-dati-reali" type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={checked}
          aria-describedby="rdi-dati-reali-help" onChange={(e) => onChange(e.target.checked)} />
        <label htmlFor="rdi-dati-reali" className="text-sm font-medium">Dati reali (materiale della Banca d'Italia)</label>
      </div>
      <p id="rdi-dati-reali-help" className={`ml-6 ${typography.caption}`}>Blocca i deployment Global o non dichiarati</p>
    </CardContent></Card>
  );
}

export function DistributionCard({ t }: { t: RdiTablePreview | null }) {
  const d = distribution(t);
  return (
    <Card>
      <CardHeader title="Distribuzione nel training" />
      <CardContent className="space-y-2 py-4 text-sm">
        {!t ? <p className={typography.caption}>Disponibile dopo la lettura del training.</p> : <>
          {d.sentiment.map(([k, n, p]) => (
            <div key={k} className="space-y-0.5">
              <div className="flex justify-between text-xs"><span>{`${k.charAt(0).toUpperCase()}${k.slice(1)} ${p}% (${n})`}</span></div>
              <div className="h-1.5 rounded bg-muted"><div className="h-full rounded bg-primary" style={{ width: `${p}%` }} /></div>
            </div>
          ))}
          <p className={typography.caption}>{`Topic più frequenti: ${d.topics.map(([k, n]) => `${k} (${n})`).join(", ") || "—"} · senza topic: ${d.none}`}</p>
        </>}
      </CardContent>
    </Card>
  );
}

function trainInfo(p: RdiPreview | null): string | null {
  const t = p?.train;
  return t ? `${t.name} · ${t.righe} righe · testo «${t.colonne.text ?? "?"}», sentiment «${t.colonne.sentiment ?? "?"}», topic «${t.colonne.topic ?? "?"}»` : null;
}

/** Tappa numerata del passo Dati: numero, titolo, spiegazione breve e contenuto. */
function Stage({ n, title, description, children, muted }: { n: number; title: string; description: string; children?: ReactNode; muted?: boolean }) {
  return (
    <section aria-labelledby={`rdi-tappa-${n}`} className={cn("rounded-lg border bg-card p-5", muted && "opacity-60")}>
      <div className="mb-4 flex items-start gap-3">
        <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">{n}</span>
        <div>
          <h2 id={`rdi-tappa-${n}`} className="text-base font-semibold">{title}</h2>
          <p className={typography.caption}>{description}</p>
        </div>
      </div>
      {children && <div className="space-y-4 sm:pl-10">{children}</div>}
    </section>
  );
}

const SOURCES: { value: DataSource; title: string; when: string; what: string }[] = [
  { value: "bank", title: "File della Banca", when: "Il giorno della prova",
    what: "Carichi training, test e tassonomia ricevuti dal Portale Gare. Il giro è segnato come «dati reali»: solo deployment in zona UE." },
  { value: "synthetic", title: "Dati sintetici", when: "Per provare il percorso",
    what: "Il sistema genera training, test, tassonomia e golden con i parametri che scegli. Nessun costo, nessun dato reale." },
];

/** Scelta della fonte: due schede grandi, una sola attiva (gruppo di radio). */
export function SourceChoice({ value, onChange }: { value: DataSource | null; onChange: (s: DataSource) => void }) {
  return (
    <fieldset className="grid gap-3 md:grid-cols-2">
      <legend className="sr-only">Da dove arrivano i dati</legend>
      {SOURCES.map((o) => {
        const on = value === o.value;
        return (
          <label key={o.value} className={cn("flex cursor-pointer gap-3 rounded-lg border-2 p-4 transition-colors",
            on ? "border-primary bg-accent/40" : "border-border hover:border-primary/50")}>
            <input type="radio" name="rdi-fonte" value={o.value} checked={on} onChange={() => onChange(o.value)}
              className="mt-1 h-4 w-4 accent-[hsl(var(--primary))]" />
            <span className="space-y-1">
              <span className="block font-semibold">{o.title}</span>
              <span className="block text-xs font-medium uppercase tracking-wide text-primary">{o.when}</span>
              <span className={cn("block", typography.caption)}>{o.what}</span>
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}

/** Riepilogo di quanto è stato letto: una riga per file con l'esito. */
function ReadSummary({ preview }: { preview: RdiPreview }) {
  const t = preview.taxonomy;
  const rows: [string, string | null][] = [
    ["Training", preview.train ? `${preview.train.righe} post etichettati` : null],
    ["Test", preview.test ? `${preview.test.righe} post da classificare` : null],
    ["Tassonomia", t ? `${t.topic} topic (${t.macro_topic} macro-topic, ${t.specificazioni} specificazioni), ${t.con_propagazione} con propagazione` : null],
    ["Golden", preview.golden ? `${preview.golden.righe} etichette attese per il test` : "nessuno (facoltativo)"],
  ];
  return (
    <dl className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
      {rows.map(([k, v]) => (
        <div key={k} className="rounded-md border px-3 py-2">
          <dt className={typography.label}>{k}</dt>
          <dd className="text-sm">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Passo 1 in tre tappe: 1) nome e configurazioni del giro, 2) da dove arrivano i dati (file della Banca, con «dati reali»,
 *  o dati sintetici), 3) controllo di quanto è stato letto, colonne e tutte le righe; l'avvio è nella barra in basso. */
export function DataStepView({ draft, onChange, onSource, preview, previewBusy, settings, busy, onReread, onRetryPreview, onSynthetic, onRehearsal,
  startError, previewError }: {
  draft: Draft; onChange: (p: Partial<Draft>) => void; preview: RdiPreview | null; previewBusy: boolean;
  /** Cambio della fonte dei dati (toglie i file dell'altra fonte). */
  onSource: (s: DataSource) => void;
  settings: RdiSettingsResponse | null; busy: boolean; onReread: () => void; onSynthetic: (p: RdiSyntheticParams) => void; onRehearsal: () => void;
  /** Rilancia la lettura dei file dopo un errore dell'anteprima. */
  onRetryPreview: () => void;
  /** La lettura dei file non è riuscita (rete, server): l'anteprima manca. */
  previewError?: string | null;
  /** Errore dell'avvio (es. 422/409 «Giro con dati reali bloccato: …» del backend), mostrato com'è. */
  startError?: string | null;
}) {
  const tax = preview?.taxonomy;
  const src = draft.source;
  const loaded = !!(draft.train && draft.test && draft.taxonomy);
  const full = !!preview && !!(preview.train?.righe_tutte || preview.test?.righe_tutte);
  const colsOpen = draft.colsTouched || (!!preview && !preview.ok);
  let check: ReactNode;
  if (!loaded) {
    check = <EmptyState title={src === "synthetic" ? "Genera i dati sintetici" : "Carica training, test e tassonomia"}
      description={src === "synthetic" ? "Imposta i parametri nella tappa 2 e premi «Genera e carica»: i dati compaiono qui."
        : "CSV (separatore ; , o tab, qualunque codifica), Excel o JSON: le colonne si riconoscono da sole e qui si possono correggere."} />;
  } else if (previewBusy && !preview) {
    check = <TableSkeleton rows={6} label="Lettura dei file" />;
  } else if (!preview) {
    check = previewError ? (
      <div className="flex flex-wrap items-center gap-3">
        <InlineMessage tone="error">{previewError}</InlineMessage>
        <Button size="sm" variant="outline" onClick={onRetryPreview}>Rileggi</Button>
      </div>
    ) : <p className={typography.muted}>Anteprima non disponibile</p>;
  } else {
    check = <>
      {preview.errors.map((e) => <InlineMessage key={e} tone="error">{e}</InlineMessage>)}
      {preview.ok && <InlineMessage tone="success">Dati letti correttamente: controlla le righe qui sotto, poi premi «Avvia elaborazione».</InlineMessage>}
      <ReadSummary preview={preview} />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <details open={colsOpen} className="rounded-md border px-4 py-3">
          <summary className="cursor-pointer text-sm font-medium">Colonne riconosciute e prime righe (da correggere solo se sbagliate)</summary>
          <div className="mt-3 space-y-3">
            {preview.train && <PreviewCard title="Training" t={preview.train} roles={["id", "text", "sentiment", "topic"]} cols={draft.trainCols}
              onCol={(r, c) => onChange({ trainCols: { ...draft.trainCols, [r]: c }, colsTouched: true })} />}
            {preview.test && <PreviewCard title="Test" t={preview.test} roles={["id", "text"]} cols={draft.testCols}
              onCol={(r, c) => onChange({ testCols: { ...draft.testCols, [r]: c }, colsTouched: true })} />}
            {draft.colsTouched && <Button size="sm" variant="outline" disabled={previewBusy} onClick={onReread}>Rileggi con queste colonne</Button>}
          </div>
        </details>
        <DistributionCard t={preview.train ?? null} />
      </div>
      {full && <DataViewer preview={preview} />}
    </>;
  }
  return (
    <div className="space-y-5">
      {startError && <InlineMessage tone="error">{startError.startsWith("Giro con dati reali bloccato") ? startError : `Errore: ${startError}`}</InlineMessage>}
      <p className={cn("rounded-lg bg-muted/50 px-4 py-3", typography.caption)}>
        <strong className="text-foreground">Come si procede.</strong>{" "}
        Prepari il giro in tre tappe: imposti nome e configurazioni e le confermi, scegli da dove arrivano i dati, li controlli e premi «Avvia elaborazione» in basso a destra.
        Dopo l'avvio il giro passa da solo all'Elaborazione; a fine elaborazione c'è la Revisione dei casi incerti, poi la Consegna dei file.
      </p>
      <Stage n={1} title="Imposta il giro" description="Nome e configurazioni dei motori: partono dal profilo attivo (Modelli AI) e le modifiche valgono solo per questo giro.">
        <label className="flex flex-wrap items-center gap-2 text-sm">
          <span className="font-medium">Nome del giro (facoltativo)</span>
          <TextInput className="w-80" value={draft.label} placeholder="es. Prova 17/12 – dataset Banca" onChange={(e) => onChange({ label: e.target.value })} />
        </label>
        <RunConfigCard settings={settings} values={draft.opts} confirmed={draft.configOk}
          onChange={(k, v) => onChange(changeOption(draft, k, v))} onConfirm={() => onChange({ configOk: true })} />
      </Stage>
      <Stage n={2} title="Da dove arrivano i dati?" description="Scegli una delle due strade: cambiando strada i file dell'altra si tolgono.">
        <SourceChoice value={src} onChange={onSource} />
        {src === "bank" && <>
          <div className="grid gap-2">
            <FileSlot label="Training (etichettato)" accept={ACCEPT_TABLE} file={draft.train} onFile={(f) => onChange({ train: f })} info={trainInfo(preview)} />
            <FileSlot label="Test (da classificare)" accept={ACCEPT_TABLE} file={draft.test} onFile={(f) => onChange({ test: f })}
              info={preview?.test ? `${preview.test.name} · ${preview.test.righe} righe` : null} />
            <FileSlot label="Tassonomia (JSON)" accept=".json" file={draft.taxonomy} onFile={(f) => onChange({ taxonomy: f })}
              info={tax ? `${tax.topic} topic (${tax.macro_topic} macro-topic, ${tax.specificazioni} specificazioni), ${tax.con_propagazione} con propagazione` : null} />
            <FileSlot label="Golden (facoltativo, solo prove interne)" accept={ACCEPT_TABLE} file={draft.golden} onFile={(f) => onChange({ golden: f })} />
          </div>
          <RealDataCard checked={draft.realData} onChange={(v) => onChange({ realData: v })} />
        </>}
        {src === "synthetic" && <>
          {loaded && <InlineMessage tone="success">{`Dati generati: ${draft.label || "dati sintetici"}. Puoi cambiare i parametri e rigenerare.`}</InlineMessage>}
          <SyntheticCard busy={busy} onGenerate={onSynthetic} onRehearsal={onRehearsal} />
          <p className={typography.caption}>Dati sintetici: il giro non è segnato come «dati reali», quindi può usare qualunque deployment configurato.</p>
        </>}
      </Stage>
      <Stage n={3} title="Controlla i dati e avvia" muted={!src}
        description={src ? "Quanto è stato letto, le colonne riconosciute, la distribuzione e tutte le righe. Se è tutto a posto premi «Avvia elaborazione» in basso a destra."
          : "Disponibile dopo la scelta della tappa 2."}>
        {src && check}
      </Stage>
    </div>
  );
}

/** Passo 1 di un giro già avviato: cosa è stato usato (sola lettura). */
export function DataSummary({ run }: { run: RdiRun }) {
  const c = run.config ?? {};
  const rows: [string, string][] = [
    ["Training", run.files.train], ["Test", run.files.test], ["Tassonomia", run.files.taxonomy],
    ["Golden", run.files.golden ?? "—"], ["Profilo", run.profile ?? "—"],
    ["Motori", `sentiment ${String(c.sentiment_engine ?? run.engines.sentiment_engine ?? "—")}, topic ${String(c.topic_engine ?? run.engines.topic_engine ?? "—")}`],
    ["Modello linguistico", String(c.llm_model || run.engines.llm_model || "nessuno")],
    ["Embedding", String(c.embedding_model || run.engines.embedding_model || "solo TF-IDF")],
    ["Dati reali", run.real_data ? "sì: solo deployment in zona UE" : "no"],
  ];
  return (
    <Card>
      <CardHeader title="Dati e configurazione del giro" description="Il giro usa i file e la configurazione congelati all'avvio" />
      <CardContent className="py-4">
        <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[180px_minmax(0,1fr)]">
          {rows.map(([k, v]) => <Fragment key={k}><dt className={typography.label}>{k}</dt><dd>{v}</dd></Fragment>)}
        </dl>
      </CardContent>
    </Card>
  );
}

import { useEffect, useMemo, useState } from "react";
import { PlugZap, RotateCcw, Save } from "lucide-react";
import { RdiField, RdiLlmTest, RdiSettingsResponse, RdiValues, getRdiSettings, saveRdiSettings, testRdiLlm } from "@/api";
import { Button } from "@/components/ui/button";
import { Panel } from "../widgets";

const INPUT = "h-8 w-full max-w-md rounded-md border bg-background px-2 text-sm";

/** Controllo di un parametro, scelto dal tipo dichiarato nello schema del backend. */
export function FieldControl({ f, value, models, onChange }: {
  f: RdiField; value: string | number | boolean | undefined; models: { id: string; label: string }[];
  onChange: (v: string | number | boolean) => void;
}) {
  const id = `rdi-${f.key}`;
  if (f.type === "bool") {
    return (
      <label className="flex items-center gap-2 text-sm">
        <input id={id} type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />
        {value ? "Sì" : "No"}
      </label>
    );
  }
  if (f.type === "select") {
    return (
      <select id={id} className={INPUT} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
        {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    );
  }
  if (f.type === "number") {
    return <input id={id} type="number" className={`${INPUT} max-w-40`} min={f.min} max={f.max} value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />;
  }
  if (f.type === "model") {
    // Elenco dei modelli con chiave configurata, ma si può scrivere qualunque azure/<deployment>.
    return (
      <>
        <input id={id} list={`${id}-list`} className={INPUT} placeholder="es. azure/gpt-4o-mini — vuoto = nessun LLM"
          value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
        <datalist id={`${id}-list`}>{models.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</datalist>
      </>
    );
  }
  return <input id={id} className={INPUT} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />;
}

export function groupFields(schema: RdiField[]): [string, RdiField[]][] {
  const out: Record<string, RdiField[]> = {};
  for (const f of schema) (out[f.group] ??= []).push(f);
  return Object.entries(out);
}

/** Configurazione della valutazione su dataset: i valori qui diventano i default di ogni nuovo giro. */
export function RdiConfig({ onSaved }: { onSaved?: () => void }) {
  const [data, setData] = useState<RdiSettingsResponse | null>(null);
  const [values, setValues] = useState<RdiValues>({});
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [test, setTest] = useState<RdiLlmTest | null>(null);
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    getRdiSettings().then((d) => { setData(d); setValues(d.values); }).catch((e) => setErr(String(e.message ?? e)));
  }, []);
  const dirty = useMemo(() => data !== null && JSON.stringify(values) !== JSON.stringify(data.values), [data, values]);
  if (err && !data) return <p className="text-sm text-destructive">Errore: {err}</p>;
  if (!data) return <p className="text-sm text-muted-foreground">Caricamento…</p>;

  const set = (k: string, v: string | number | boolean) => { setValues((x) => ({ ...x, [k]: v })); setMsg(null); };
  const save = () => {
    setSaving(true); setErr(null);
    saveRdiSettings(values)
      .then((r) => { setData({ ...data, values: r.values }); setValues(r.values); setMsg("Impostazioni salvate"); onSaved?.(); })
      .catch((e) => setErr(String(e.message ?? e))).finally(() => setSaving(false));
  };
  const runTest = () => {
    setTesting(true); setTest(null);
    testRdiLlm(values).then(setTest).catch((e) => setTest({ ok: false, error: String(e.message ?? e) })).finally(() => setTesting(false));
  };

  return (
    <div className="space-y-4">
      {groupFields(data.schema).map(([group, fields]) => (
        <Panel key={group} title={group}
          action={group.startsWith("Modello linguistico") ? (
            <Button size="sm" variant="outline" className="h-7 gap-1" disabled={testing || !values.llm_model} onClick={runTest}>
              <PlugZap className="h-3.5 w-3.5" /> {testing ? "Prova in corso…" : "Prova connessione"}
            </Button>) : undefined}>
          <div className="divide-y">
            {fields.map((f) => (
              <div key={f.key} className="grid gap-1 py-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] md:gap-4">
                <div>
                  <label htmlFor={`rdi-${f.key}`} className="text-sm font-medium">{f.label}</label>
                  <p className="text-xs text-muted-foreground">{f.description}</p>
                </div>
                <div className="flex flex-col justify-center gap-1">
                  <FieldControl f={f} value={values[f.key]} models={data.models} onChange={(v) => set(f.key, v)} />
                  {values[f.key] !== data.defaults[f.key] && (
                    <button type="button" className="w-fit text-xs text-muted-foreground underline" onClick={() => set(f.key, data.defaults[f.key])}>
                      Ripristina predefinito ({String(data.defaults[f.key]) || "vuoto"})
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {group.startsWith("Modello linguistico") && test && (
            <p className={`mt-2 text-sm ${test.ok ? "text-emerald-700" : "text-destructive"}`} role="status">
              {test.ok ? `Connessione riuscita con ${test.model}: risposta in ${test.latency_ms} ms («${test.reply}»).`
                : `Connessione non riuscita${test.model ? ` con ${test.model}` : ""}: ${test.error}`}
            </p>
          )}
          {group.startsWith("Modello linguistico") && (
            <p className="mt-2 text-xs text-muted-foreground">
              La chiave del provider (es. Azure AI Foundry) si inserisce in Impostazioni › Chiavi dei provider, dove resta cifrata.
              La prova usa i valori di questa pagina anche se non ancora salvati.
            </p>
          )}
        </Panel>
      ))}
      <div className="sticky bottom-0 flex items-center gap-2 border-t bg-background py-3">
        <Button size="sm" className="h-8 gap-1" disabled={!dirty || saving} onClick={save}><Save className="h-3.5 w-3.5" /> {saving ? "Salvataggio…" : "Salva impostazioni"}</Button>
        <Button size="sm" variant="outline" className="h-8 gap-1" disabled={!dirty || saving} onClick={() => setValues(data.values)}><RotateCcw className="h-3.5 w-3.5" /> Annulla modifiche</Button>
        {msg && <span className="text-sm text-emerald-700" role="status">{msg}</span>}
        {err && <span className="text-sm text-destructive" role="alert">{err}</span>}
      </div>
    </div>
  );
}

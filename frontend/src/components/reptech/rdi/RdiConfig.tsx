import type { RdiField } from "@/api";

// La modifica delle impostazioni è passata in Modelli AI; qui restano il
// controllo di un parametro (usato dal passo Dati di un nuovo giro per le scelte del singolo giro) e il raggruppamento.

const INPUT = "h-8 w-full max-w-md rounded-md border bg-background px-2 text-sm";

/** Controllo di un parametro, scelto dal tipo dichiarato nello schema del backend. */
export function FieldControl({ f, value, models, onChange, describedBy }: {
  f: RdiField; value: string | number | boolean | undefined; models: { id: string; label: string }[];
  onChange: (v: string | number | boolean) => void;
  /** id del testo d'aiuto collegato al controllo */
  describedBy?: string;
}) {
  const id = `rdi-${f.key}`;
  if (f.type === "bool") {
    return (
      <label className="flex items-center gap-2 text-sm">
        <input id={id} type="checkbox" aria-describedby={describedBy} checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />
        {value ? "Sì" : "No"}
      </label>
    );
  }
  if (f.type === "select") {
    return (
      <select id={id} aria-describedby={describedBy} className={INPUT} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
        {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    );
  }
  if (f.type === "number") {
    return <input id={id} type="number" aria-describedby={describedBy} className={`${INPUT} max-w-40`} min={f.min} max={f.max} value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />;
  }
  if (f.type === "model") {
    // Elenco dei modelli con chiave configurata, ma si può scrivere qualunque azure/<deployment>.
    return (
      <>
        <input id={id} aria-describedby={describedBy} list={`${id}-list`} className={INPUT} placeholder="es. azure/gpt-4o-mini — vuoto = nessun LLM"
          value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
        <datalist id={`${id}-list`}>{models.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</datalist>
      </>
    );
  }
  return <input id={id} aria-describedby={describedBy} className={INPUT} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />;
}

export function groupFields(schema: RdiField[]): [string, RdiField[]][] {
  const out: Record<string, RdiField[]> = {};
  for (const f of schema) (out[f.group] ??= []).push(f);
  return Object.entries(out);
}

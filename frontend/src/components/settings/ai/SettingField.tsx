import type { AiModel, RdiField, RdiValues } from "@/api";
import { FormField, NativeSelect, TextInput } from "@/design-system";

type Value = string | number | boolean | undefined;

/** Controllo di un parametro dello schema RDI, pronto per `FormField` (riceve id e attributi aria). */
export function SettingControl({ f, value, models, onChange, id, ...aria }: {
  f: RdiField; value: Value; models: AiModel[]; onChange: (v: string | number | boolean) => void;
  id?: string; "aria-describedby"?: string; "aria-invalid"?: boolean; "aria-required"?: boolean;
}) {
  if (f.type === "bool") {
    return (
      <span className="flex items-center gap-2 text-sm">
        <input id={id} {...aria} type="checkbox" className="h-4 w-4 accent-[hsl(var(--primary))]" checked={Boolean(value)}
          onChange={(e) => onChange(e.target.checked)} />
        <span aria-hidden="true">{value ? "Sì" : "No"}</span>
      </span>
    );
  }
  if (f.type === "select") {
    return (
      <NativeSelect id={id} {...aria} className="max-w-md" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
        {f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </NativeSelect>
    );
  }
  if (f.type === "number") {
    return <TextInput id={id} {...aria} type="number" className="max-w-40" min={f.min} max={f.max} value={String(value ?? "")}
      onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))} />;
  }
  if (f.type === "model") {
    return (
      <>
        <TextInput id={id} {...aria} list={`${id}-list`} className="max-w-md" placeholder="es. azure/gpt-4o-mini — vuoto = nessun LLM"
          value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
        <datalist id={`${id}-list`}>{models.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}</datalist>
      </>
    );
  }
  return <TextInput id={id} {...aria} className="max-w-md" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />;
}

/** Elenco di parametri in riga (etichetta+descrizione | controllo), con «Ripristina predefinito». */
export function SettingFields({ fields, values, defaults, models, onChange, helpers }: {
  fields: RdiField[]; values: RdiValues; defaults: RdiValues; models: AiModel[];
  onChange: (key: string, v: string | number | boolean) => void;
  /** testo d'aiuto al posto della descrizione dello schema */
  helpers?: Record<string, string>;
}) {
  return (
    <div className="divide-y divide-border">
      {fields.map((f) => (
        <FormField key={f.key} inline id={`ai-${f.key}`} label={f.label} helper={helpers?.[f.key] ?? f.description}
          extra={(values[f.key] ?? "") !== (defaults[f.key] ?? "") ? (
            <button type="button" className="w-fit text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
              onClick={() => onChange(f.key, defaults[f.key])}>
              Ripristina predefinito ({String(defaults[f.key]) || "vuoto"})
            </button>) : undefined}>
          <SettingControl f={f} value={values[f.key]} models={models} onChange={(v) => onChange(f.key, v)} />
        </FormField>
      ))}
    </div>
  );
}

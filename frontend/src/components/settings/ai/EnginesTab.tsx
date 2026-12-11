import { RotateCcw, Save } from "lucide-react";
import type { AiModel, RdiSettingsResponse, RdiValues } from "@/api";
import { groupFields } from "@/components/reptech/rdi/RdiConfig";
import { Button, Card, CardContent, CardHeader } from "@/design-system";
import { engineFields } from "./aiHelpers";
import { SettingFields } from "./SettingField";

/** Motori RDI: scelta dei motori, topic modeling, metriche e riproducibilità. */
export function EnginesTab({ settings, models, draft, onChange }: {
  settings: Pick<RdiSettingsResponse, "schema" | "defaults">; models: AiModel[]; draft: RdiValues;
  onChange: (key: string, v: string | number | boolean) => void;
}) {
  return (
    <div className="space-y-6">
      {groupFields(engineFields(settings.schema)).map(([group, fields]) => (
        <Card key={group}>
          <CardHeader title={group} />
          <CardContent className="py-1">
            <SettingFields fields={fields} values={draft} defaults={settings.defaults} models={models} onChange={onChange} />
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

/** Barra di salvataggio unica della pagina: sta sotto l'area che scorre, quindi non copre il contenuto. */
export function SaveBar({ changed, saving, msg, onSave, onReset }: {
  changed: number; saving: boolean; msg: { ok: boolean; text: string } | null; onSave: () => void; onReset: () => void;
}) {
  const dirty = changed > 0;
  return (
    <div className="flex shrink-0 flex-wrap items-center gap-2 border-t border-border bg-card px-6 py-3">
      <Button size="sm" className="h-8 gap-1" disabled={!dirty || saving} onClick={onSave}>
        <Save className="h-3.5 w-3.5" /> {saving ? "Salvataggio…" : "Salva"}</Button>
      <Button size="sm" variant="outline" className="h-8 gap-1" disabled={!dirty || saving} onClick={onReset}>
        <RotateCcw className="h-3.5 w-3.5" /> Annulla modifiche</Button>
      {msg ? <p role={msg.ok ? "status" : "alert"} className={`text-sm ${msg.ok ? "text-pos" : "text-neg"}`}>{msg.text}</p>
        : <span className="text-xs text-muted-foreground">{dirty ? `${changed} ${changed === 1 ? "modifica non salvata" : "modifiche non salvate"}` : "Nessuna modifica"}</span>}
    </div>
  );
}

import { RegistryModel } from "@/api";

/** Scelta del modello tra quelli del registro (RF-IA-RETR-OBB-001); vuoto = modello attivo. */
export function ModelPicker({ models, value, onChange, label = "Modello" }: {
  models: RegistryModel[]; value?: number; onChange: (id: number | undefined) => void; label?: string;
}) {
  return (
    <label className="flex items-center gap-1 text-xs text-muted-foreground">
      {label}
      <select aria-label={label} className="h-8 max-w-72 rounded-md border bg-background px-2 text-sm text-foreground"
        value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}>
        <option value="">Attivo{models.find((m) => m.active) ? ` · ${models.find((m) => m.active)!.label}` : ""}</option>
        {models.filter((m) => !m.active).map((m) => (
          <option key={m.id} value={m.id} title={m.version}>{m.label} ({m.created_at ? new Date(m.created_at).toLocaleDateString("it-IT") : "—"})</option>
        ))}
      </select>
    </label>
  );
}

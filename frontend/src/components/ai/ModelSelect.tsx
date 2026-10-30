import { useEffect, useState } from "react";
import { AiModel, getAiModels } from "@/api";

const TIER_LABEL: Record<string, string> = { top: "Migliori", balanced: "Bilanciati", cheap: "Economici", free: "Gratuiti" };
const TIER_ORDER = ["top", "balanced", "cheap", "free"];
export const OTHER = "__other__";

export function useModelSelect() {
  const [models, setModels] = useState<AiModel[]>([]);
  const [model, setModel] = useState<string>("");
  const [custom, setCustom] = useState<string>("");
  useEffect(() => {
    getAiModels().then((r) => {
      setModels(r.models);
      setModel(r.default && r.models.some((m) => m.id === r.default) ? r.default : (r.models[0]?.id ?? OTHER));
    }).catch(() => { setModels([]); setModel(OTHER); });
  }, []);
  const chosenModel = model === OTHER ? custom.trim() : model;
  return { models, model, setModel, custom, setCustom, chosenModel };
}

/** `label`: accessible name; pages with two selects (Report: analysis + questions) give each its own */
export function ModelSelect({ models, model, onModel, label = "Modello" }: { models: AiModel[]; model: string; onModel: (m: string) => void; label?: string }) {
  const grouped = TIER_ORDER
    .map((tier) => ({ tier, items: models.filter((m) => m.tier === tier) }))
    .filter((g) => g.items.length > 0);
  return (
    <select className="h-8 max-w-[200px] rounded-md border border-input bg-background px-2 text-xs"
      value={model} onChange={(e) => onModel(e.target.value)} aria-label={label}>
      {grouped.map((g) => (
        <optgroup key={g.tier} label={TIER_LABEL[g.tier] ?? g.tier}>
          {g.items.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
        </optgroup>
      ))}
      <option value={OTHER}>Altro (id modello personalizzato)…</option>
    </select>
  );
}

export function ModelCustomInput({ model, custom, onCustom }: { model: string; custom: string; onCustom: (v: string) => void }) {
  if (model !== OTHER) return null;
  return (
    <input className="h-8 w-full rounded-md border border-input bg-background px-2 text-sm"
      aria-label="Id del modello personalizzato"
      placeholder="id del modello (es. openrouter/...:free)" value={custom} onChange={(e) => onCustom(e.target.value)} />
  );
}

export function ModelHelp() {
  return (
    <p className="text-xs text-muted-foreground">
      Più in alto = qualità migliore, più in basso = più economico. La chiave di accesso si imposta in Collegamenti.
    </p>
  );
}

import { useEffect, useState } from "react";
import { AiModel, RegistryModel, getAiModels, getReptechFiltersMeta, listModels } from "@/api";
import { Button } from "@/components/ui/button";
import { Bias, Evaluation } from "./monitor/Evaluation";
import { Models } from "./monitor/Models";
import { Playground } from "./monitor/Playground";

const TABS = [
  { id: "playground", label: "Playground" },
  { id: "evaluation", label: "Valutazione" },
  { id: "bias", label: "Bias" },
  { id: "models", label: "Modelli e versioni" },
] as const;
type Tab = (typeof TABS)[number]["id"];

/** Sezione "Monitoraggio dei modelli" (RF-WEB-MON, RF-IA-MON, RF-IA-RETR): solo RepTech Supervisor. */
export function ReptechMonitor({ projectId }: { projectId: number }) {
  const [tab, setTab] = useState<Tab>("playground");
  const [models, setModels] = useState<RegistryModel[]>([]);
  const [entities, setEntities] = useState<{ key: string; name: string }[]>([]);
  const [available, setAvailable] = useState<AiModel[]>([]);
  const [tick, setTick] = useState(0);
  useEffect(() => { listModels(projectId).then(setModels).catch(() => setModels([])); }, [projectId, tick]);
  useEffect(() => {
    getReptechFiltersMeta(projectId).then((m) => setEntities(m.entities)).catch(() => setEntities([]));
    getAiModels().then((r) => setAvailable(r.models)).catch(() => setAvailable([]));
  }, [projectId]);
  const usable = models.filter((m) => m.rebuildable || m.active);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-1">
        {TABS.map((t) => (
          <Button key={t.id} size="sm" variant={t.id === tab ? "default" : "outline"} className="h-8" onClick={() => setTab(t.id)}>{t.label}</Button>
        ))}
      </div>
      {tab === "playground" && <Playground projectId={projectId} models={usable} entities={entities} />}
      {tab === "evaluation" && <Evaluation projectId={projectId} models={usable} />}
      {tab === "bias" && <Bias projectId={projectId} models={usable} />}
      {tab === "models" && <Models projectId={projectId} models={models} available={available} onChanged={() => setTick((t) => t + 1)} />}
    </div>
  );
}

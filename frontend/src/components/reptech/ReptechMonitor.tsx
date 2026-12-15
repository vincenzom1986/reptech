import { useEffect, useState } from "react";
import { AiModel, RegistryModel, getAiModels, getReptechFiltersMeta, listModels } from "@/api";
import { Bias, Evaluation } from "./monitor/Evaluation";
import { Models } from "./monitor/Models";
import { Playground } from "./monitor/Playground";

export type MonitorTab = "playground" | "evaluation" | "bias" | "models";

/** Sezione "Monitoraggio dei modelli" (RF-WEB-MON, RF-IA-MON, RF-IA-RETR): solo RepTech Supervisor.
 *  La parte da mostrare la sceglie il menu. */
export function ReptechMonitor({ projectId, tab, onOpenAi }: { projectId: number; tab: MonitorTab; onOpenAi?: () => void }) {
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
      {tab === "playground" && <Playground projectId={projectId} models={usable} entities={entities} />}
      {tab === "evaluation" && <Evaluation projectId={projectId} models={usable} />}
      {tab === "bias" && <Bias projectId={projectId} models={usable} />}
      {tab === "models" && <Models projectId={projectId} models={models} available={available} onChanged={() => setTick((t) => t + 1)} onOpenAi={onOpenAi} />}
    </div>
  );
}

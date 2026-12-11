import type { AiDeployment, RdiField, RdiValues } from "@/api";

/** Provider via API (stessa lista del backend): il deployment è la parte dopo la prima «/». */
export const API_PROVIDERS = ["azure", "azure_ai", "openai", "cohere"];

/** Campi per scheda. Connessioni: endpoint e versione; Modelli: LLM ed embedding; Motori: il resto. */
export const CONNECTION_KEYS = ["azure_api_base", "azure_api_version"];
export const MODEL_KEYS = ["llm_model", "llm_reasoning_effort", "llm_timeout", "llm_concurrency", "llm_batch_size",
  "llm_topic_names", "embedding_model"];
export const ENGINE_GROUPS = ["Motori", "Topic modeling", "Metriche e riproducibilità"];

export function deploymentOf(model: unknown): string | null {
  if (typeof model !== "string" || !model.includes("/")) return null;
  const [provider, ...rest] = model.split("/");
  return API_PROVIDERS.includes(provider) ? rest.join("/") : null;
}

/** Deployment usati dalla configurazione che NON possono ricevere dati reali (come il backend). */
export function residencyProblems(deployments: AiDeployment[], values: RdiValues): string[] {
  const byName = new Map(deployments.map((d) => [d.name.toLowerCase(), d]));
  const out: string[] = [];
  for (const [key, role] of [["llm_model", "Modello LLM"], ["embedding_model", "Embedding"]] as const) {
    const dep = deploymentOf(values[key]);
    if (dep === null) continue;
    const d = byName.get(dep.toLowerCase());
    if (!d) out.push(`${role} «${dep}»: residenza dei dati non dichiarata (Impostazioni › Intelligenza artificiale › Connessioni)`);
    else if (d.residency !== "eu") out.push(`${role} «${dep}»: deployment Global, i dati possono essere elaborati fuori dall'UE`);
  }
  return out;
}

const REASONING: Record<string, string> = { "": "non inviato", none: "nessuno", low: "basso", medium: "medio", high: "alto" };

/** Riepilogo in una riga di un profilo o delle impostazioni correnti. */
export function profileSummary(values: RdiValues): string {
  const llm = String(values.llm_model ?? "");
  const emb = String(values.embedding_model ?? "");
  const effort = String(values.llm_reasoning_effort ?? "");
  const parts = [llm ? `LLM ${deploymentOf(llm) ?? llm}` : "nessun LLM"];
  if (llm) parts.push(`ragionamento: ${REASONING[effort] ?? effort}`);
  const embDep = deploymentOf(emb);
  parts.push(!emb ? "embedding: solo TF-IDF" : embDep ? `embedding ${embDep}` : `embedding ${emb.split("/").pop()} (locale)`);
  parts.push(`motori ${values.sentiment_engine ?? "auto"}/${values.topic_engine ?? "auto"}`);
  return parts.join(" · ");
}

export function pick(values: RdiValues, keys: string[]): RdiValues {
  return Object.fromEntries(keys.filter((k) => k in values).map((k) => [k, values[k]]));
}

export function changedKeys(a: RdiValues, b: RdiValues, keys: string[]): string[] {
  return keys.filter((k) => (a[k] ?? "") !== (b[k] ?? ""));
}

export function modelFields(schema: RdiField[]): RdiField[] {
  return MODEL_KEYS.map((k) => schema.find((f) => f.key === k)).filter((f): f is RdiField => !!f);
}

export function engineFields(schema: RdiField[]): RdiField[] {
  return schema.filter((f) => ENGINE_GROUPS.includes(f.group) && f.key !== "llm_topic_names" && !MODEL_KEYS.includes(f.key));
}

/** Chiavi gestite dalla barra di salvataggio comune a Modelli e Motori. */
export function editableKeys(schema: RdiField[]): string[] {
  return [...modelFields(schema), ...engineFields(schema)].map((f) => f.key);
}

export function formatWhen(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString("it-IT", { dateStyle: "short", timeStyle: "short" });
}

/** Esito della prova di un deployment, indicizzato per nome. */
export interface DeploymentCheck { ok: boolean; latency_ms?: number; reply?: string; error?: string; running?: boolean }
export type DeploymentChecks = Record<string, DeploymentCheck>;

/** Nome libero per la copia di un profilo: «X (copia)», poi «X (copia 2)»… */
export function copyName(name: string, existing: string[]): string {
  const taken = new Set(existing.map((n) => n.toLowerCase()));
  for (let i = 1; ; i++) {
    const n = `${name} (copia${i > 1 ? ` ${i}` : ""})`;
    if (!taken.has(n.toLowerCase())) return n;
  }
}

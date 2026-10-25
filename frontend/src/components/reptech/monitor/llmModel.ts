import { RegistryModel } from "@/api";

/** True when the chosen model (or the active one, if none is chosen) is an LLM: only then
 *  the action needs the AI switch. The lexical model works with the AI off. */
export function pickedUsesLlm(models: RegistryModel[], modelId: number | undefined): boolean {
  const picked = models.find((m) => (modelId === undefined ? m.active : m.id === modelId));
  return picked ? picked.backend === "llm" : false;
}

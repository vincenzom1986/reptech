import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { RegistryModel } from "@/api";
import { Bias, Evaluation } from "./Evaluation";
import { pickedUsesLlm } from "./llmModel";

const model = (id: number, backend: string, active: boolean): RegistryModel => ({
  id, version: `${backend}@v1`, backend, label: backend, params: {}, active, predictions: 0,
  created_at: null, rebuildable: true,
});
const lexicon = [model(1, "lexicon", true)];
const llm = [model(2, "llm", true)];

describe("pickedUsesLlm", () => {
  it("uses the active model when none is picked", () => {
    expect(pickedUsesLlm(lexicon, undefined)).toBe(false);
    expect(pickedUsesLlm(llm, undefined)).toBe(true);
    expect(pickedUsesLlm([], undefined)).toBe(false);
  });
  it("uses the picked model", () => {
    expect(pickedUsesLlm([...lexicon, model(3, "llm", false)], 3)).toBe(true);
    expect(pickedUsesLlm([...llm, model(4, "lexicon", false)], 4)).toBe(false);
  });
});

describe("Evaluation and Bias run buttons", () => {
  it("lexicon model: plain buttons, always shown", () => {
    expect(renderToStaticMarkup(<Evaluation projectId={1} models={lexicon} />)).toContain("Valuta</button>");
    expect(renderToStaticMarkup(<Bias projectId={1} models={lexicon} />)).toContain("Misura</button>");
  });
  it("LLM model: behind AiAction (nothing until the AI status is known)", () => {
    expect(renderToStaticMarkup(<Evaluation projectId={1} models={llm} />)).not.toContain("Valuta</button>");
    expect(renderToStaticMarkup(<Bias projectId={1} models={llm} />)).not.toContain("Misura</button>");
  });
});

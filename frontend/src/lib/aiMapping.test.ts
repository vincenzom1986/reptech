import { describe, expect, it } from "vitest";
import { mergeAiProposals } from "./aiMapping";

const p = (column: string, canonical_field: string | null) => ({ column, canonical_field, confidence: 0.6, source: "ai" });
describe("mergeAiProposals", () => {
  it("fills only empty columns and never overwrites", () => {
    const out = mergeAiProposals({ a: "text" }, [p("a", "channel"), p("b", "author_handle"), p("c", null)]);
    expect(out).toEqual({ a: "text", b: "author_handle" });
  });
  it("does not mutate the input", () => {
    const cur = {};
    mergeAiProposals(cur, [p("b", "text")]);
    expect(cur).toEqual({});
  });
});

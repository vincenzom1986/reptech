import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { FileMappingCard } from "./FileMappingCard";
import type { FilePreview } from "@/api";

const file = (cols: string[]): FilePreview => ({
  dataset_id: 1, filename: "a.csv", file_format: "csv", encoding: "utf-8", delimiter: ",", granularity: "mentions",
  fingerprint: "x", source_tool: null, will_skip: false, warnings: [], sample_rows: [],
  proposed_mapping: cols.map((c) => ({ column: c, canonical_field: null, confidence: 0, source: "none" })),
});

describe("FileMappingCard AI button", () => {
  it("never shows the AI action when the file is ready (status ok)", () => {
    const mapping = { a: "published_at", b: "text", c: "channel", d: "author_handle", e: "sentiment" };
    const html = renderToStaticMarkup(<FileMappingCard file={file(["a", "b", "c", "d", "e"])} fields={[]} mapping={mapping} onField={() => {}} projectId={1} onAiProposals={() => {}} />);
    expect(html).not.toContain("Suggerisci con AI");
    expect(html).not.toContain("Disponibile con l");
  });
});

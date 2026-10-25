import { useState } from "react";
import { ColumnProposal, FilePreview, SchemaField, suggestMappingAi } from "@/api";
import { AiAction } from "@/components/ai/AiAction";
import { aiErrorText } from "@/lib/aiStatus";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { fieldCoverage, reviewHintText } from "@/lib/coverage";
import { ColumnRow } from "./ColumnRow";

function sampleFor(samples: Record<string, unknown>[], column: string): string {
  for (const row of samples) {
    const v = row[column];
    if (v !== null && v !== undefined && String(v).trim() !== "") return String(v);
  }
  return "";
}

export function FileMappingCard({
  file, fields, mapping, onField, projectId, onAiProposals,
}: {
  file: FilePreview;
  fields: SchemaField[];
  mapping: Record<string, string>;
  onField: (column: string, field: string) => void;
  projectId: number;
  /** the AI's proposals for this file: the parent applies them only to columns that are still empty */
  onAiProposals: (proposals: ColumnProposal[]) => void;
}) {
  const [aiBusy, setAiBusy] = useState(false);
  const [aiMsg, setAiMsg] = useState<string | null>(null);
  async function askAi() {
    setAiBusy(true); setAiMsg(null);
    try {
      const proposals = await suggestMappingAi(projectId, file.dataset_id, mapping);
      const n = proposals.filter((p) => p.canonical_field && !mapping[p.column]).length;
      onAiProposals(proposals);
      setAiMsg(n > 0 ? `L'AI ha proposto ${n} ${n === 1 ? "colonna" : "colonne"}: puoi cambiarle dal menu.` : "L'AI non ha trovato altre colonne da assegnare.");
    } catch (e) {
      setAiMsg(aiErrorText(e, "Suggerimento AI non disponibile"));
    } finally { setAiBusy(false); }
  }
  const coverage = fieldCoverage(mapping);
  const missing = coverage.filter((c) => !c.covered).length;
  const status: "ready" | "review" | "skip" = file.will_skip ? "skip" : missing === 0 ? "ready" : "review";
  const statusChip = {
    ready: <Badge variant="secondary" className="bg-pos/15 text-pos">✓ pronto</Badge>,
    review: <Badge variant="outline" className="border-amber-500/40 text-amber-800">⚠ da rivedere</Badge>,
    skip: <Badge variant="outline">saltato</Badge>,
  }[status];
  const demotedByField = new Map<string, string[]>();
  for (const p of file.proposed_mapping) {
    if (p.source === "demoted" && p.demoted_for) {
      demotedByField.set(p.demoted_for, [...(demotedByField.get(p.demoted_for) ?? []), p.column]);
    }
  }
  const fieldLabel = (f: string) => f;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0 pb-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="truncate font-mono text-sm">{file.filename}</span>
          <Badge variant="secondary" className="shrink-0">{file.granularity}</Badge>
        </div>
        {statusChip}
      </CardHeader>
      <CardContent>
        {status === "review" && (
          <p className="mb-2 flex items-start gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 p-2 text-xs text-amber-700">
            <span aria-hidden>⚠</span>
            <span>
              {reviewHintText(
                coverage.filter((c) => !c.covered).map((c) => c.label),
                // Stessa fonte da cui deriva `coverage` (il mapping corrente) → non possono divergere.
                { urlMapped: Object.values(mapping).includes("url") },
              )}
            </span>
          </p>
        )}
        {status === "review" && (
          <div className="mb-2 space-y-1">
            <AiAction feature="mapping" projectId={projectId} params={{ mapping, dataset_id: file.dataset_id }} variant="outline" label={aiBusy ? "Sto chiedendo all'AI…" : "Suggerisci con AI"} onRun={askAi} disabled={aiBusy} />
            {aiMsg && <p role="status" className="text-xs text-muted-foreground">{aiMsg}</p>}
          </div>
        )}
        {demotedByField.size > 0 && (
          <div className="mb-2 rounded-md border border-border bg-muted/40 p-2 text-xs text-muted-foreground">
            {[...demotedByField.entries()].map(([field, cols]) => (
              <p key={field}>
                Anche {cols.join(", ")} {cols.length > 1 ? "potevano" : "poteva"} essere «{fieldLabel(field)}» — cambia dal menu se preferisci.
              </p>
            ))}
          </div>
        )}
        {file.warnings.map((w, i) => <p key={i} className="mb-1 text-xs text-amber-800">{w}</p>)}
        {!file.will_skip && (
          <>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs text-muted-foreground">
                  <th className="py-1 pr-3 font-medium">Colonna · esempio</th>
                  <th className="py-1 pr-3 font-medium">Campo canonico</th>
                  <th className="py-1 pr-3 font-medium">Affidabilità</th>
                  <th className="py-1 font-medium">Fonte</th>
                </tr>
              </thead>
              <tbody>
                {file.proposed_mapping.map((p) => (
                  <ColumnRow key={p.column} proposal={p} sample={sampleFor(file.sample_rows, p.column)}
                    fields={fields} value={mapping[p.column] ?? ""} onChange={(f) => onField(p.column, f)} />
                ))}
              </tbody>
            </table>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <span className="text-muted-foreground">Campi chiave:</span>
              {coverage.map((c) => (
                <span key={c.field} className={c.covered ? "text-pos" : "text-amber-800"}>{c.label} {c.covered ? "✓" : "✗"}</span>
              ))}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}

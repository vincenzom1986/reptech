import { useEffect, useState } from "react";
import { toast } from "sonner";
import {
  ColumnProposal, ConfirmFileItem, IngestPreview, IngestResultItem, SchemaField,
  confirmIngest, getSchemaFields,
} from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { FileMappingCard } from "@/components/ingest/FileMappingCard";
import { formatInt } from "@/lib/formatNumber";
import { mergeAiProposals } from "@/lib/aiMapping";

function Stepper({ step }: { step: 1 | 2 }) {
  return (
    <div className="flex items-center gap-2 text-xs">
      <span className={step === 1 ? "font-semibold text-primary" : "text-muted-foreground"}>1 · Mappatura</span>
      <span className="text-muted-foreground">→</span>
      <span className={step === 2 ? "font-semibold text-primary" : "text-muted-foreground"}>2 · Esito</span>
    </div>
  );
}

export function MappingReview({
  projectId, preview, onDone,
}: {
  projectId: number;
  preview: IngestPreview;
  onDone: () => void;
}) {
  const [fields, setFields] = useState<SchemaField[]>([]);
  const [maps, setMaps] = useState<Record<number, Record<string, string>>>(() => {
    const initial: Record<number, Record<string, string>> = {};
    for (const f of preview.files) {
      initial[f.dataset_id] = {};
      for (const c of f.proposed_mapping) if (c.canonical_field) initial[f.dataset_id][c.column] = c.canonical_field;
    }
    return initial;
  });
  const [results, setResults] = useState<IngestResultItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { getSchemaFields().then(setFields).catch(() => setFields([])); }, []);

  function setField(datasetId: number, column: string, field: string) {
    setMaps((prev) => {
      const next = { ...prev, [datasetId]: { ...prev[datasetId] } };
      if (field) next[datasetId][column] = field; else delete next[datasetId][column];
      return next;
    });
  }

  function applyAi(datasetId: number, proposals: ColumnProposal[]) {
    setMaps((prev) => ({ ...prev, [datasetId]: mergeAiProposals(prev[datasetId] ?? {}, proposals) }));
  }

  async function handleConfirm() {
    setError(null); setBusy(true);
    const items: ConfirmFileItem[] = preview.files.map((f) => ({
      dataset_id: f.dataset_id, mapping: maps[f.dataset_id] ?? {}, source_tool: f.source_tool,
    }));
    try {
      const r = await confirmIngest(projectId, preview.upload_id, items);
      setResults(r.results);
      const total = r.results.reduce((s, x) => s + x.rows_ok, 0);
      toast.success(`Import completato: ${formatInt(total)} mention importate`);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (results) {
    return (
      <div className="space-y-4">
        <Stepper step={2} />
        <div className="grid gap-3 md:grid-cols-2">
          {results.map((r) => (
            <Card key={r.dataset_id}>
              <CardContent className="p-4">
                <div className="truncate font-mono text-sm">{r.filename}</div>
                <div className="mt-1 text-sm text-muted-foreground">
                  {r.status} — importate {r.rows_ok}/{r.rows_total}{r.rows_skipped ? ` · scartate ${r.rows_skipped}` : ""}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
        <Button onClick={onDone}>Chiudi</Button>
      </div>
    );
  }

  const skipped = preview.files.filter((f) => f.will_skip).length;
  return (
    <div className="space-y-4">
      <Stepper step={1} />
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="text-sm text-muted-foreground">{preview.files.length} file{skipped ? ` · ${skipped} saltati` : ""}</div>
          <Button onClick={handleConfirm} disabled={busy}>{busy ? "Importazione…" : "Conferma e importa"}</Button>
        </CardContent>
      </Card>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {preview.files.map((f) => (
        <FileMappingCard key={f.dataset_id} file={f} fields={fields}
          mapping={maps[f.dataset_id] ?? {}} onField={(col, fl) => setField(f.dataset_id, col, fl)}
          projectId={projectId} onAiProposals={(ps) => applyAi(f.dataset_id, ps)} />
      ))}
    </div>
  );
}

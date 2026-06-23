import { useEffect, useState } from "react";
import {
  ConfirmFileItem,
  IngestPreview,
  IngestResultItem,
  SchemaField,
  confirmIngest,
  getSchemaFields,
} from "../api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function MappingReview({
  projectId,
  preview,
  onDone,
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
      for (const c of f.proposed_mapping) {
        if (c.canonical_field) initial[f.dataset_id][c.column] = c.canonical_field;
      }
    }
    return initial;
  });
  const [results, setResults] = useState<IngestResultItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSchemaFields().then(setFields).catch(() => setFields([]));
  }, []);

  function setField(datasetId: number, column: string, field: string) {
    setMaps((prev) => {
      const next = { ...prev, [datasetId]: { ...prev[datasetId] } };
      if (field) next[datasetId][column] = field;
      else delete next[datasetId][column];
      return next;
    });
  }

  async function handleConfirm() {
    setError(null);
    const items: ConfirmFileItem[] = preview.files.map((f) => ({
      dataset_id: f.dataset_id,
      mapping: maps[f.dataset_id] ?? {},
      source_tool: f.source_tool,
    }));
    try {
      const r = await confirmIngest(projectId, preview.upload_id, items);
      setResults(r.results);
    } catch (e) {
      setError(String(e));
    }
  }

  if (results) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">Esito import</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="space-y-1 text-sm">
            {results.map((r) => (
              <li key={r.dataset_id}>
                <span className="font-mono">{r.filename}</span>: {r.status} — OK {r.rows_ok}/{r.rows_total}
                {r.rows_skipped ? ` (scartate ${r.rows_skipped})` : ""}
              </li>
            ))}
          </ul>
          <Button className="mt-4" onClick={onDone}>
            Chiudi
          </Button>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Conferma mapping</CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        {preview.files.map((f) => (
          <div key={f.dataset_id} className="border rounded p-3">
            <div className="flex items-center justify-between mb-2">
              <span className="font-mono text-sm">{f.filename}</span>
              <Badge variant={f.will_skip ? "outline" : "secondary"}>
                {f.granularity}{f.will_skip ? " — saltato" : ""}
              </Badge>
            </div>
            {f.warnings.map((w, i) => (
              <p key={i} className="text-yellow-700 text-xs mb-1">{w}</p>
            ))}
            {!f.will_skip && (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left border-b">
                    <th className="py-1 pr-3">Colonna</th>
                    <th className="py-1 pr-3">Campo canonico</th>
                    <th className="py-1 pr-3">Conf.</th>
                    <th className="py-1 pr-3">Fonte</th>
                  </tr>
                </thead>
                <tbody>
                  {f.proposed_mapping.map((c) => (
                    <tr key={c.column} className="border-b">
                      <td className="py-1 pr-3 font-mono">{c.column}</td>
                      <td className="py-1 pr-3">
                        <select
                          className="border rounded px-1 py-0.5"
                          value={maps[f.dataset_id]?.[c.column] ?? ""}
                          onChange={(e) => setField(f.dataset_id, c.column, e.target.value)}
                        >
                          <option value="">(ignora)</option>
                          {fields.map((sf) => (
                            <option key={sf.field} value={sf.field}>{sf.field}</option>
                          ))}
                        </select>
                      </td>
                      <td className="py-1 pr-3">{c.confidence ? c.confidence.toFixed(2) : ""}</td>
                      <td className="py-1 pr-3">
                        <Badge variant="secondary" className="text-xs">{c.source}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        ))}
        {error && <p className="text-destructive">{error}</p>}
        <Button onClick={handleConfirm}>
          Conferma e importa
        </Button>
      </CardContent>
    </Card>
  );
}

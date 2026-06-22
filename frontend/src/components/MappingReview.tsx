import { useEffect, useState } from "react";
import {
  ConfirmFileItem,
  IngestPreview,
  IngestResultItem,
  SchemaField,
  confirmIngest,
  getSchemaFields,
} from "../api";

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
      <div className="p-4 border rounded-lg">
        <h2 className="font-semibold mb-2">Esito import</h2>
        <ul className="space-y-1 text-sm">
          {results.map((r) => (
            <li key={r.dataset_id}>
              <span className="font-mono">{r.filename}</span>: {r.status} — OK {r.rows_ok}/{r.rows_total}
              {r.rows_skipped ? ` (scartate ${r.rows_skipped})` : ""}
            </li>
          ))}
        </ul>
        <button className="mt-4 bg-black text-white px-3 py-1 rounded" onClick={onDone}>
          Chiudi
        </button>
      </div>
    );
  }

  return (
    <div className="p-4 border rounded-lg space-y-6">
      <h2 className="font-semibold">Conferma mapping</h2>
      {preview.files.map((f) => (
        <div key={f.dataset_id} className="border rounded p-3">
          <div className="flex items-center justify-between mb-2">
            <span className="font-mono text-sm">{f.filename}</span>
            <span className={`text-xs px-2 py-0.5 rounded ${f.will_skip ? "bg-yellow-100 text-yellow-800" : "bg-gray-100"}`}>
              {f.granularity}{f.will_skip ? " — saltato" : ""}
            </span>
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
                      <span className="text-xs px-1.5 py-0.5 rounded bg-gray-100">{c.source}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ))}
      {error && <p className="text-red-600">{error}</p>}
      <button className="bg-black text-white px-3 py-1 rounded" onClick={handleConfirm}>
        Conferma e importa
      </button>
    </div>
  );
}

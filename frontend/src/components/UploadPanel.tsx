import { useState } from "react";
import { IngestResult, ingestCsv } from "../api";

export function UploadPanel({ projectId, onIngested }: { projectId: number; onIngested: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [mapping, setMapping] = useState(
    '{\n  "Author": "author_handle",\n  "Message": "text",\n  "Sentiment": "sentiment",\n  "Likes": "likes",\n  "Date": "published_at"\n}',
  );
  const [result, setResult] = useState<IngestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleUpload() {
    setError(null);
    setResult(null);
    if (!file) {
      setError("Seleziona un file CSV");
      return;
    }
    let parsed: Record<string, string>;
    try {
      parsed = JSON.parse(mapping);
    } catch {
      setError("Il mapping non è JSON valido");
      return;
    }
    try {
      const r = await ingestCsv(projectId, file, parsed);
      setResult(r);
      onIngested();
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Carica CSV</h2>
      <input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="mb-2" />
      <textarea
        className="border rounded w-full h-40 font-mono text-sm p-2 mb-2"
        value={mapping}
        onChange={(e) => setMapping(e.target.value)}
      />
      <button className="bg-black text-white px-3 py-1 rounded" onClick={handleUpload}>
        Importa
      </button>
      {error && <p className="text-red-600 mt-2">{error}</p>}
      {result && (
        <p className="text-green-700 mt-2">
          OK: {result.rows_ok}/{result.rows_total} righe (scartate {result.rows_skipped})
        </p>
      )}
    </div>
  );
}

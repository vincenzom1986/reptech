import { useState } from "react";
import { IngestPreview, previewIngest } from "../api";

export function UploadPanel({
  projectId,
  onPreview,
}: {
  projectId: number;
  onPreview: (preview: IngestPreview) => void;
}) {
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleUpload() {
    setError(null);
    if (files.length === 0) {
      setError("Seleziona uno o più file (CSV/Excel/zip)");
      return;
    }
    setLoading(true);
    try {
      const preview = await previewIngest(projectId, files);
      onPreview(preview);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Carica file</h2>
      <input
        type="file"
        accept=".csv,.tsv,.xlsx,.zip"
        multiple
        onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        className="mb-2"
      />
      <button
        className="bg-black text-white px-3 py-1 rounded disabled:opacity-50"
        onClick={handleUpload}
        disabled={loading}
      >
        {loading ? "Analisi…" : "Analizza"}
      </button>
      {error && <p className="text-red-600 mt-2">{error}</p>}
    </div>
  );
}

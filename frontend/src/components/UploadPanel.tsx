import { useState } from "react";
import { IngestPreview, previewIngest } from "../api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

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
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">Carica file</CardTitle>
      </CardHeader>
      <CardContent>
        <input
          type="file"
          accept=".csv,.tsv,.xlsx,.zip"
          multiple
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          className="mb-2"
        />
        <Button onClick={handleUpload} disabled={loading}>
          {loading ? "Analisi…" : "Analizza"}
        </Button>
        {error && <p className="text-destructive mt-2">{error}</p>}
      </CardContent>
    </Card>
  );
}

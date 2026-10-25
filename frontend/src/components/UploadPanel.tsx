import { useState } from "react";
import { IngestPreview, previewIngest } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BrandwatchUploadTab } from "./BrandwatchUploadTab";

function fmtSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function UploadPanel({
  projectId, onPreview, allowBrandwatch = true,
}: {
  projectId: number;
  allowBrandwatch?: boolean;
  onPreview: (preview: IngestPreview) => void;
}) {
  const [tabState, setTab] = useState<"file" | "bw">("file");
  const tab = allowBrandwatch ? tabState : "file";
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [drag, setDrag] = useState(false);

  function addFiles(list: FileList | null) {
    if (!list) return;
    setFiles((prev) => [...prev, ...Array.from(list)]);
  }
  function removeFile(i: number) { setFiles((prev) => prev.filter((_, idx) => idx !== i)); }

  async function handleUpload() {
    setError(null);
    if (files.length === 0) { setError("Seleziona uno o più file (CSV/Excel/zip)"); return; }
    setLoading(true);
    try { onPreview(await previewIngest(projectId, files)); }
    catch (e) { setError(String(e)); }
    finally { setLoading(false); }
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle>Importa dati</CardTitle>
            <p className="mt-1 text-xs text-muted-foreground">
              Carica un export di social listening e ottieni indici di reputazione, temi e un report pronto per il management.
            </p>
          </div>
          {allowBrandwatch && <div className="flex gap-1 text-xs">
            <button onClick={() => setTab("file")}
              className={`rounded-md px-3 py-1 transition-colors ${tab === "file" ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground"}`}>
              Da file
            </button>
            <button onClick={() => setTab("bw")}
              className={`rounded-md px-3 py-1 transition-colors ${tab === "bw" ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground"}`}>
              Da Brandwatch
            </button>
          </div>}
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        {tab === "bw" && <BrandwatchUploadTab projectId={projectId} />}
        {tab === "file" && <>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files); }}
          className={`grid place-items-center rounded-lg border-2 border-dashed p-6 text-center text-sm transition-colors ${drag ? "border-primary bg-accent" : "border-border text-muted-foreground"}`}
        >
          <div>
            <p>Trascina qui i file (CSV · Excel · zip)</p>
            <label className="mt-2 inline-block cursor-pointer text-primary underline">
              oppure sfoglia
              <input type="file" accept=".csv,.tsv,.xlsx,.zip" multiple className="hidden"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
            </label>
          </div>
        </div>
        {files.length > 0 && (
          <ul className="space-y-1 text-sm">
            {files.map((f, i) => (
              <li key={i} className="flex items-center justify-between gap-2 rounded-md border border-border px-2 py-1">
                <span className="truncate">{f.name} <span className="text-xs text-muted-foreground">· {fmtSize(f.size)}</span></span>
                <button onClick={() => removeFile(i)} className="text-xs text-muted-foreground hover:text-destructive">rimuovi</button>
              </li>
            ))}
          </ul>
        )}
        <Button onClick={handleUpload} disabled={loading}>{loading ? "Analisi…" : "Analizza"}</Button>
        {error && <p className="text-sm text-destructive">{error}</p>}
        </>}
      </CardContent>
    </Card>
  );
}

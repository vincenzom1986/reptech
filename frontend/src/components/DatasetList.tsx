import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Dataset, deleteDataset, listDatasets } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { datasetLabel, datasetRowsLabel } from "@/lib/datasetLabel";
import { sourceLabel } from "@/lib/sourceLabel";

export function DatasetList({ projectId, reloadKey, onChanged }: { projectId: number; reloadKey: number; onChanged: () => void }) {
  const [datasets, setDatasets] = useState<Dataset[] | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);

  useEffect(() => { listDatasets(projectId).then(setDatasets).catch(() => setDatasets([])); }, [projectId, reloadKey]);

  async function remove(id: number) {
    await deleteDataset(projectId, id);
    setConfirming(null);
    onChanged();
  }

  if (!datasets) return null;
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle>Dataset caricati</CardTitle></CardHeader>
      <CardContent>
        {datasets.length === 0 && <p className="text-sm text-muted-foreground">nessun dataset caricato</p>}
        <ul className="space-y-1.5 text-sm">
          {datasets.map((d) => (
            <li key={d.id} className="flex items-center gap-2">
              <span className="truncate" title={d.filename}>{datasetLabel(d.filename, d.source_tool)}</span>
              <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                {sourceLabel(d.source_tool)}
              </span>
              <span className="shrink-0 text-xs text-muted-foreground">
                {datasetRowsLabel(d.rows_ok, d.rows_total)} · caricato il {new Date(d.created_at).toLocaleDateString("it-IT")}
              </span>
              {d.rows_ok === 0 && d.rows_total === 0 && (
                <span className="shrink-0 text-xs text-muted-foreground">
                  — vuoto: nel periodo non c'erano mention o l'importazione non è riuscita. Se ne aspettavi, eliminalo e ripeti l'importazione.
                </span>
              )}
              <span className="ml-auto flex shrink-0 items-center gap-1">
                {confirming === d.id ? (
                  <>
                    <span className="text-xs text-muted-foreground">Confermi l&apos;eliminazione?</span>
                    <Button size="sm" variant="destructive" className="h-7" onClick={() => remove(d.id)}>Elimina</Button>
                    <Button size="sm" variant="outline" className="h-7" autoFocus onClick={() => setConfirming(null)}>Annulla</Button>
                  </>
                ) : (
                  <button type="button" aria-label={`Elimina il dataset ${datasetLabel(d.filename, d.source_tool)}`} onClick={() => setConfirming(d.id)}
                    className="rounded-sm text-muted-foreground hover:text-destructive focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

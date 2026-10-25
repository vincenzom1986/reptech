import { RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { getIndexConfig, bwSyncConfig, bwSyncDelete, IndexConfigData } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Switch } from "@/components/ui/switch";

type BwSync = NonNullable<IndexConfigData["bw_sync"]>;

export function BwSyncCard({ projectId, emptyHint }: { projectId: number; emptyHint?: string }) {
  const [bwSync, setBwSync] = useState<BwSync | null | undefined>(undefined);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmingRemove, setConfirmingRemove] = useState(false);

  useEffect(() => {
    getIndexConfig(projectId)
      .then((cfg) => setBwSync(cfg.bw_sync ?? null))
      .catch(() => setBwSync(null));
  }, [projectId]);

  if (bwSync === undefined) return null;
  if (bwSync === null) return emptyHint ? <p className="text-xs text-muted-foreground">{emptyHint}</p> : null;

  async function toggleEnabled() {
    if (!bwSync) return;
    setSaving(true);
    setError(null);
    try {
      await bwSyncConfig(projectId, {
        enabled: !bwSync.enabled,
        schedule: bwSync.schedule,
        bw_project_id: bwSync.bw_project_id,
        bw_query_id: bwSync.bw_query_id,
      });
      setBwSync({ ...bwSync, enabled: !bwSync.enabled });
      toast.success(bwSync.enabled ? "Sync disabilitato" : "Sync abilitato");
    } catch {
      setError("Errore nel salvare la configurazione sync.");
      toast.error("Errore nel salvare la configurazione sync.");
    } finally {
      setSaving(false);
    }
  }

  async function changeSchedule(schedule: "daily" | "weekly") {
    if (!bwSync) return;
    setSaving(true);
    setError(null);
    try {
      await bwSyncConfig(projectId, {
        enabled: bwSync.enabled,
        schedule,
        bw_project_id: bwSync.bw_project_id,
        bw_query_id: bwSync.bw_query_id,
      });
      setBwSync({ ...bwSync, schedule });
      toast.success("Frequenza aggiornata");
    } catch {
      setError("Errore nel salvare la configurazione sync.");
      toast.error("Errore nel salvare la configurazione.");
    } finally {
      setSaving(false);
    }
  }

  async function disableSync() {
    setSaving(true);
    setError(null);
    try {
      await bwSyncDelete(projectId);
      setBwSync(null);
      toast.success("Connessione Brandwatch rimossa");
    } catch {
      setError("Errore nel disabilitare il sync.");
      toast.error("Errore nel disabilitare il sync.");
    } finally {
      setSaving(false);
    }
  }

  const lastSync = bwSync.last_synced_at
    ? new Date(bwSync.last_synced_at).toLocaleString("it-IT")
    : "non ancora eseguita";
  const schedules: { value: "daily" | "weekly"; label: string }[] = [
    { value: "daily", label: "Giornaliera" },
    { value: "weekly", label: "Settimanale" },
  ];

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2">
          <RefreshCw className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          Sincronizzazione Brandwatch automatica
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-muted-foreground">
          <span>Ultima sincronizzazione: <strong className="text-foreground">{lastSync}</strong></span>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2">
            <span id="bw-sync-frequency" className="text-muted-foreground">Frequenza</span>
            <div role="group" aria-labelledby="bw-sync-frequency" className="flex gap-1 text-xs">
              {schedules.map((o) => (
                <button key={o.value} type="button" aria-pressed={bwSync.schedule === o.value}
                  onClick={() => bwSync.schedule !== o.value && changeSchedule(o.value)} disabled={saving}
                  className={`rounded-md px-3 py-1 transition-colors disabled:opacity-60 ${bwSync.schedule === o.value ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground"}`}>
                  {o.label}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-muted-foreground">
            <Switch checked={bwSync.enabled} onCheckedChange={toggleEnabled} disabled={saving} label="Sincronizzazione attiva" />
            {bwSync.enabled ? "Attiva" : "Disattivata"}
          </label>
          <span className="ml-auto flex items-center gap-1">
            {confirmingRemove ? (
              <>
                <span className="text-xs text-muted-foreground">Confermi?</span>
                <Button size="sm" variant="destructive" className="h-7" onClick={disableSync} disabled={saving}>Rimuovi</Button>
                <Button size="sm" variant="outline" className="h-7" onClick={() => setConfirmingRemove(false)}>Annulla</Button>
              </>
            ) : (
              <button type="button" aria-label="Rimuovi sincronizzazione" onClick={() => setConfirmingRemove(true)} disabled={saving}
                className="flex items-center gap-1 text-xs text-muted-foreground hover:text-destructive">
                <Trash2 className="h-4 w-4" aria-hidden="true" /> Rimuovi
              </button>
            )}
          </span>
        </div>
        {error && <p className="text-xs text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}

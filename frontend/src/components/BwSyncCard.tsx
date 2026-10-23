import { useEffect, useState } from "react";
import { toast } from "sonner";
import { getIndexConfig, bwSyncConfig, bwSyncDelete, IndexConfigData } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type BwSync = NonNullable<IndexConfigData["bw_sync"]>;

export function BwSyncCard({ projectId }: { projectId: number }) {
  const [bwSync, setBwSync] = useState<BwSync | null | undefined>(undefined);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getIndexConfig(projectId)
      .then((cfg) => setBwSync(cfg.bw_sync ?? null))
      .catch(() => setBwSync(null));
  }, [projectId]);

  if (bwSync === undefined || bwSync === null) return null;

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
    : "Mai";

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm flex items-center gap-2">
          ⟳ Sync Brandwatch automatico
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex flex-wrap gap-x-6 gap-y-1 text-muted-foreground">
          <span>Ultima sync: <strong className="text-foreground">{lastSync}</strong></span>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="text-muted-foreground">Frequenza:</label>
          <select
            value={bwSync.schedule}
            onChange={(e) => changeSchedule(e.target.value as "daily" | "weekly")}
            disabled={saving}
            className="rounded-md border border-input bg-background px-2 py-1 text-sm"
          >
            <option value="daily">Giornaliera</option>
            <option value="weekly">Settimanale</option>
          </select>
          <Button
            size="sm"
            variant={bwSync.enabled ? "default" : "outline"}
            onClick={toggleEnabled}
            disabled={saving}
          >
            {bwSync.enabled ? "Attivo ●" : "Disattivo ○"}
          </Button>
          <Button size="sm" variant="ghost" onClick={disableSync} disabled={saving}
            className="text-destructive hover:text-destructive">
            Rimuovi sync
          </Button>
        </div>
        {error && <p className="text-xs text-destructive">{error}</p>}
      </CardContent>
    </Card>
  );
}

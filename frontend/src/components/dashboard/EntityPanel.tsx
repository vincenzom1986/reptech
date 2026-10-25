import { useEffect, useState } from "react";
import { AnalyticsFilters, Entities, fetchEntities } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EntityList } from "./EntityList";

export function EntityPanel({ projectId, filters, autoLoad = false }: { projectId: number; filters: AnalyticsFilters; autoLoad?: boolean }) {
  const [data, setData] = useState<Entities | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    setData(null);
    setError(false);
    if (!autoLoad) return;
    let cancelled = false;
    setLoading(true);
    fetchEntities(projectId, filters)
      .then((d) => { if (!cancelled) setData(d); })
      .catch(() => { if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, filters, autoLoad]);

  function load() {
    setLoading(true); setError(false);
    fetchEntities(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }
  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-lg font-semibold">Entità ricorrenti</CardTitle>
        {!data && !autoLoad && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
            {loading ? "Carico…" : "Mostra entità ricorrenti"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Dati non disponibili.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Hashtag e @menzioni citati nei post (case-insensitive), con volume e sentiment.</p>}
        {data && (
          <div className="grid gap-3 sm:grid-cols-2">
            <EntityList title="▤ Hashtag" items={data.hashtags} />
            <EntityList title="@ Menzioni" items={data.mentions} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

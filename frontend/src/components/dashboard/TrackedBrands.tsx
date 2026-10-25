import { useEffect, useState } from "react";
import { AnalyticsFilters, BrandComparisonRow, fetchBrandComparison } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { BrandComparisonTable } from "@/components/BrandComparisonTable";

export function TrackedBrands({ projectId, filters, autoLoad = false }: { projectId: number; filters: AnalyticsFilters; autoLoad?: boolean }) {
  const [data, setData] = useState<BrandComparisonRow[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    setData(null);
    setError(false);
    if (!autoLoad) return;
    let cancelled = false;
    setLoading(true);
    fetchBrandComparison(projectId, filters)
      .then((d) => { if (!cancelled) setData(d); })
      .catch(() => { if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, filters, autoLoad]);

  function load() {
    setLoading(true); setError(false);
    fetchBrandComparison(projectId, filters)
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }
  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-base font-medium">Confronto brand tracciati</CardTitle>
        {!data && !autoLoad && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
            {loading ? "Carico…" : "Confronta"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Nessun brand tracciato o dati non disponibili. Configura i brand in Impostazioni indici.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Volume, share of voice e sentiment dei brand configurati per il progetto.</p>}
        {data && <BrandComparisonTable rows={data} />}
      </CardContent>
    </Card>
  );
}

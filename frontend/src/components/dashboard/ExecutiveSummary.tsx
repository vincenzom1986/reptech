import { useState } from "react";
import { AnalyticsFilters, ExecutiveSummary as ExecSummary, fetchExecutiveSummary } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function ExecutiveSummary({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ExecSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  function load() {
    setLoading(true); setError(false);
    fetchExecutiveSummary(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">Sintesi per il management</CardTitle>
        <button onClick={load} disabled={loading}
          className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
          {loading ? "Genero…" : data ? "Rigenera" : "Genera riepilogo"}
        </button>
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Riepilogo non disponibile.</p>}
        {!data && !error && (
          <p className="text-xs text-muted-foreground">
            Sintesi AI dei dati filtrati (momentum, picchi, indici, sentiment, canali).
          </p>
        )}
        {data && (
          <div className="space-y-3">
            <p className="text-base font-semibold leading-snug">{data.headline}</p>
            <ul className="space-y-1">
              {data.bullets.map((b, i) => (
                <li key={i} className="flex gap-2 text-sm text-muted-foreground">
                  <span className="text-primary">•</span><span>{b}</span>
                </li>
              ))}
            </ul>
            {data.needs_generation && (
              <p className="text-xs text-muted-foreground">
                Genera la tassonomia (tab Temi) per un riepilogo più ricco.
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

import { useEffect, useState } from "react";
import { AnalyticsFilters, Momentum, fetchMomentum } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDelta, deltaTone } from "@/lib/momentumFormat";
import { formatDecimal, formatInt } from "@/lib/formatNumber";

const TONE: Record<string, string> = { pos: "text-pos", neg: "text-neg", neutral: "text-muted-foreground" };

export function WhatsChanging({ projectId, filters, autoLoad = false }: { projectId: number; filters: AnalyticsFilters; autoLoad?: boolean }) {
  const [data, setData] = useState<Momentum | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  useEffect(() => {
    setData(null);
    setError(false);
    if (!autoLoad) return;
    let cancelled = false;
    setLoading(true);
    fetchMomentum(projectId, filters)
      .then((d) => { if (!cancelled) setData(d); })
      .catch(() => { if (!cancelled) setError(true); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [projectId, filters, autoLoad]);

  function load() {
    setLoading(true); setError(false);
    fetchMomentum(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-base font-medium">Cosa sta cambiando</CardTitle>
        {!data && !autoLoad && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted transition-colors duration-150 disabled:opacity-50">
            {loading ? "Carico…" : "Mostra cosa sta cambiando"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Dati non disponibili.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Confronto col periodo precedente di pari durata.</p>}
        {data && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {data.kpis.map((k) => (
                <div key={k.key} className="rounded-lg border border-border p-2">
                  <div className="text-xs text-muted-foreground">{k.label}</div>
                  <div className="text-lg font-semibold">
                    {k.kind === "share" ? `${formatDecimal(k.current, 1)}%` : formatInt(k.current)}
                  </div>
                  <div className={`text-xs ${TONE[deltaTone(k.key, k.delta)]}`}>{formatDelta(k.kind, k.delta)}</div>
                </div>
              ))}
            </div>
            {data.kpis.every((k) => k.delta === null) && (
              <p className="text-xs text-muted-foreground">
                I trattini ci sono perché non c'è un periodo precedente da confrontare: scegli un periodo nei filtri (campi «Da» e «A»), o clicca una settimana nel grafico del volume.
              </p>
            )}
            {data.needs_generation ? (
              <p className="text-xs text-muted-foreground">Genera la tassonomia (tab Temi) per vedere i temi in crescita/calo.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                <MoverList title="▲ In crescita" tone="text-pos" items={data.movers.rising} />
                <MoverList title="▼ In calo" tone="text-neg" items={data.movers.falling} />
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function MoverList({ title, tone, items }: { title: string; tone: string; items: Momentum["movers"]["rising"] }) {
  return (
    <div className="rounded-lg border border-border p-3">
      <div className={`text-xs font-medium ${tone}`}>{title}</div>
      {items.length === 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">Nessuna variazione rilevante.</p>
      ) : (
        <ul className="mt-1 space-y-1">
          {items.map((t) => (
            <li key={t.id} className="flex items-center justify-between text-xs">
              <span className="truncate">{t.name}</span>
              <span className="ml-2 shrink-0 text-muted-foreground">
                <span className={tone}>{t.delta_volume_pct > 0 ? "+" : ""}{formatDecimal(t.delta_volume_pct, 1)}%</span> · {formatInt(t.volume)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

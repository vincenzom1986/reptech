import { useState } from "react";
import { Area, AreaChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AnalyticsFilters, SentimentExtremes, SentimentWeekPoint, SentimentPeak, fetchSentimentPeak } from "@/api";
import { weekRange } from "@/lib/weekRange";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PeakSays } from "./PeakSays";
import { PeakTopPost } from "./PeakTopPost";
import { formatInt } from "@/lib/formatNumber";

function SentimentPeakCard({ polarity, weekStart, fallbackTheme, projectId, filters }: {
  polarity: "positive" | "negative"; weekStart: string;
  fallbackTheme: string | null; projectId: number; filters: AnalyticsFilters;
}) {
  const [peak, setPeak] = useState<SentimentPeak | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const isPos = polarity === "positive";
  const peakKey = `${projectId}:${weekStart}:${polarity}:${JSON.stringify(filters)}`;
  const visiblePeak = loadedKey === peakKey ? peak : null;
  const theme = visiblePeak?.theme ?? fallbackTheme;

  function loadPeak() {
    setLoading(true);
    setError(false);
    fetchSentimentPeak(projectId, weekStart, polarity, filters)
      .then((p) => {
        setPeak(p);
        setLoadedKey(peakKey);
      })
      .catch(() => {
        setPeak(null);
        setLoadedKey(peakKey);
        setError(true);
      })
      .finally(() => setLoading(false));
  }

  return (
    <div className="min-w-0 rounded-lg border border-border p-3">
      <div className={`text-xs font-medium ${isPos ? "text-pos" : "text-neg"}`}>
        {isPos ? "▲ Più positiva" : "▼ Più negativa"} · {weekStart}
      </div>
      {theme && (
        <div className="mt-1 text-xs text-muted-foreground">
          Tema: <span className="font-medium text-foreground">{theme}</span>
          {visiblePeak?.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{visiblePeak.subtheme}</span></>}
        </div>
      )}
      {!visiblePeak && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span className="min-w-0 flex-1 text-muted-foreground">Post rappresentativo caricato solo su richiesta.</span>
          <button onClick={loadPeak} disabled={loading}
            className="shrink-0 whitespace-nowrap rounded-md border border-border px-2 py-1 font-medium hover:bg-muted disabled:opacity-50">
            {loading ? "Carico..." : "Mostra post rappresentativo"}
          </button>
        </div>
      )}
      {error && <div className="mt-1 text-xs text-destructive">Dettaglio non disponibile.</div>}
      {visiblePeak && <div className="min-w-0 text-xs"><PeakTopPost post={visiblePeak.top_post} nPosts={visiblePeak.n_posts} /></div>}
      <PeakSays projectId={projectId} weekStart={weekStart} filters={filters} polarity={polarity} />
    </div>
  );
}

export function SentimentOverTime({ data, extremes, projectId, filters, onFilter }: { data: SentimentWeekPoint[]; extremes: SentimentExtremes | null; projectId: number; filters: AnalyticsFilters; onFilter?: (patch: Partial<AnalyticsFilters>) => void }) {
  return (
    <Card>
      <CardHeader className="pb-2"><CardTitle className="text-lg font-semibold">Sentiment nel tempo</CardTitle></CardHeader>
      <CardContent>
        <ResponsiveContainer width="100%" height={200}>
          <AreaChart
            data={data}
            margin={{ left: -20, right: 8, top: 4 }}
            onClick={(e) => {
              if (!onFilter || !e?.activeLabel) return;
              const ws = String(e.activeLabel);
              const { from, to } = weekRange(ws);
              const isActive = filters.from === from && filters.to === to;
              onFilter(isActive ? { from: undefined, to: undefined } : { from, to });
            }}
            style={onFilter ? { cursor: "pointer" } : undefined}
          >
            <defs>
              <linearGradient id="gradPos" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--pos))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--pos))" stopOpacity={0.08} />
              </linearGradient>
              <linearGradient id="gradNeg" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="hsl(var(--neg))" stopOpacity={0.55} />
                <stop offset="100%" stopColor="hsl(var(--neg))" stopOpacity={0.08} />
              </linearGradient>
            </defs>
            <XAxis dataKey="week_start" fontSize={11} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <YAxis fontSize={11} width={52} tickFormatter={(v: number) => formatInt(v)} allowDecimals={false} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" />
            <Tooltip content={({ active, label, payload }: { active?: boolean; label?: string; payload?: { value?: number; name?: string; color?: string }[] }) => {
              if (!active || !payload?.length) return null;
              const ws = String(label);
              const isNeg = !!extremes && ws === extremes.negative.week_start;
              const isPos = !!extremes && ws === extremes.positive.week_start;
              const peakTheme = isNeg ? extremes!.negative.theme : isPos ? extremes!.positive.theme : null;
              return (
                <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
                  <div className="font-medium">{ws}</div>
                  {payload.map((p, i) => <div key={p.name || i} style={{ color: p.color }}>{p.name}: {p.value}</div>)}
                  {isNeg && <div className="mt-0.5 font-medium text-neg">▼ Picco negativi · Tema: {peakTheme ?? "—"}</div>}
                  {isPos && <div className="mt-0.5 font-medium text-pos">▲ Picco positivi · Tema: {peakTheme ?? "—"}</div>}
                </div>
              );
            }} />
            {/* NON impilato: ogni area parte da 0 → l'altezza della linea è il conteggio
                grezzo, quindi positivi e negativi sono confrontabili a colpo d'occhio (i
                neutri, ~78% e dominanti, sono nella ciambella; il volume è in "Volume nel
                tempo"). Il negativo è disegnato per secondo → sta sopra dove le aree si
                sovrappongono. */}
            <Area type="monotone" dataKey="positive" stroke="hsl(var(--pos))" fill="url(#gradPos)" strokeWidth={1.5} dot={false} name="Positivi" />
            <Area type="monotone" dataKey="negative" stroke="hsl(var(--neg))" fill="url(#gradNeg)" strokeWidth={1.5} dot={false} name="Negativi" />
            {extremes && <ReferenceDot x={extremes.positive.week_start} y={extremes.positive.count} r={6} fill="hsl(var(--pos))" stroke="white" strokeWidth={2} />}
            {extremes && <ReferenceDot x={extremes.negative.week_start} y={extremes.negative.count} r={6} fill="hsl(var(--neg))" stroke="white" strokeWidth={2} />}
          </AreaChart>
        </ResponsiveContainer>
        {extremes && (
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            <SentimentPeakCard polarity="positive" weekStart={extremes.positive.week_start}
              fallbackTheme={extremes.positive.theme} projectId={projectId} filters={filters} />
            <SentimentPeakCard polarity="negative" weekStart={extremes.negative.week_start}
              fallbackTheme={extremes.negative.theme} projectId={projectId} filters={filters} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}

import { useState } from "react";
import { Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis } from "recharts";
import { AnalyticsFilters, IndexExtremes, IndexPeak, SeriesPoint, fetchIndexPeak } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";
import { minMax } from "@/lib/extrema";
import { indexExtremeTip, indexPeakCaption } from "@/lib/indexPeak";
import { formatIndex } from "@/lib/formatNumber";
import { PeakTopPost } from "./PeakTopPost";

const TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos", down: "bg-neg/15 text-neg", flat: "bg-muted text-muted-foreground",
};

export function IndexCard({
  title, value, series, subtitle, footnotes, delta, extremes, kind, projectId, filters,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
  delta?: number | null; extremes?: IndexExtremes | null; kind: "visibility" | "reputational";
  projectId?: number; filters?: AnalyticsFilters;
}) {
  const [peak, setPeak] = useState<IndexPeak | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  const d = deltaLabel(delta ?? null);
  const ext = minMax(series, "value", "date");
  const tipByDate = new Map<string, string>();
  if (extremes) {
    tipByDate.set(extremes.max.date, indexExtremeTip(extremes.max, kind));
    tipByDate.set(extremes.min.date, indexExtremeTip(extremes.min, kind));
  }
  const extreme = extremes ? (kind === "visibility" ? extremes.max : extremes.min) : null;
  const caption = indexPeakCaption(extreme, kind);
  const canDrill = extreme !== null && projectId !== undefined;
  const peakKey = extreme ? `${projectId}:${kind}:${extreme.date}:${JSON.stringify(filters ?? {})}` : "";
  const visiblePeak = loadedKey === peakKey ? peak : null;

  function toggle() {
    if (!canDrill || !extreme || projectId === undefined) return;
    if (open) { setOpen(false); return; }
    setOpen(true);
    if (loadedKey === peakKey) return;
    setLoading(true);
    setError(false);
    fetchIndexPeak(projectId, kind, extreme.date, filters ?? {}, extreme.driver)
      .then((p) => { setPeak(p); setLoadedKey(peakKey); })
      .catch(() => { setPeak(null); setLoadedKey(peakKey); setError(true); })
      .finally(() => setLoading(false));
  }

  const renderTip = ({ active, label, payload }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const tip = label ? tipByDate.get(String(label)) : undefined;
    return (
      <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-[0_1px_2px_hsl(var(--foreground)/0.07)]">
        <div className="font-medium">{String(label)} · {formatIndex(Number(payload[0].value))}</div>
        {tip && <div className="text-muted-foreground">{tip}</div>}
      </div>
    );
  };
  return (
    <Card>
      <CardContent className="p-5">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{title}</div>
        <div className="mt-1 flex items-center gap-2">
          <div className="text-3xl font-bold tracking-tight">{formatIndex(value)}</div>
          {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONE[d.tone]}`} title="vs periodo precedente">{d.text}</span>}
        </div>
        {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
        <div className="mt-3 h-32">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={series} margin={{ left: 4, right: 8, top: 4 }}>
              <XAxis dataKey="date" fontSize={10} tickLine={false} axisLine={false} stroke="hsl(var(--muted-foreground))" minTickGap={24} />
              <Tooltip content={renderTip} />
              <Line type="monotone" dataKey="value" stroke="hsl(var(--chart))" strokeWidth={2} dot={false} />
              {ext.max && <ReferenceDot x={ext.max.label} y={ext.max.value} r={4} fill="hsl(var(--pos))" stroke="white" strokeWidth={1.5} />}
              {ext.min && <ReferenceDot x={ext.min.label} y={ext.min.value} r={4} fill="hsl(var(--neg))" stroke="white" strokeWidth={1.5} />}
            </LineChart>
          </ResponsiveContainer>
        </div>
        {caption && (canDrill ? (
          <button type="button" onClick={toggle} aria-expanded={open}
            title="Mostra il post rappresentativo di quella settimana"
            className="mt-1 rounded-sm text-left text-xs text-muted-foreground underline decoration-dotted underline-offset-2 hover:text-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring">
            {caption} {open ? "▴" : "▾"}
          </button>
        ) : (
          <p className="mt-1 text-xs text-muted-foreground">{caption}</p>
        ))}
        {open && (
          <div className="mt-2 min-w-0 rounded-lg border border-border p-3 text-xs">
            {loading && <div className="h-4 w-2/3 animate-pulse rounded bg-muted" />}
            {error && <div className="text-destructive">Dettaglio non disponibile.</div>}
            {visiblePeak && (
              <>
                <div className="text-muted-foreground">
                  Settimana dal {visiblePeak.week_start}
                  {visiblePeak.polarity && <> · solo post {visiblePeak.polarity === "negative" ? "negativi" : "positivi"}</>}
                  {visiblePeak.theme && <> · Tema: <span className="font-medium text-foreground">{visiblePeak.theme}</span></>}
                  {visiblePeak.subtheme && <> · Sottotema: <span className="font-medium text-foreground">{visiblePeak.subtheme}</span></>}
                </div>
                <PeakTopPost post={visiblePeak.top_post} nPosts={visiblePeak.n_posts} emptyLabel="Nessun post nel picco" />
              </>
            )}
          </div>
        )}
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-800">{f}</p>)}
      </CardContent>
    </Card>
  );
}

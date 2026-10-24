import { Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, TooltipProps, XAxis } from "recharts";
import { IndexExtremes, SeriesPoint } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";
import { minMax } from "@/lib/extrema";
import { indexExtremeTip, indexPeakCaption } from "@/lib/indexPeak";
import { formatIndex } from "@/lib/formatNumber";

const TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos", down: "bg-neg/15 text-neg", flat: "bg-muted text-muted-foreground",
};

export function IndexCard({
  title, value, series, subtitle, footnotes, delta, extremes, kind,
}: {
  title: string; value: number; series: SeriesPoint[]; subtitle?: string; footnotes?: string[];
  delta?: number | null; extremes?: IndexExtremes | null; kind: "visibility" | "reputational";
}) {
  const d = deltaLabel(delta ?? null);
  const ext = minMax(series, "value", "date");
  const tipByDate = new Map<string, string>();
  if (extremes) {
    tipByDate.set(extremes.max.date, indexExtremeTip(extremes.max, kind));
    tipByDate.set(extremes.min.date, indexExtremeTip(extremes.min, kind));
  }
  const caption = indexPeakCaption(extremes ? (kind === "visibility" ? extremes.max : extremes.min) : null, kind);
  const renderTip = ({ active, label, payload }: TooltipProps<number, string>) => {
    if (!active || !payload?.length) return null;
    const tip = label ? tipByDate.get(String(label)) : undefined;
    return (
      <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow-sm">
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
        {caption && <p className="mt-1 text-xs text-muted-foreground">{caption}</p>}
        {footnotes?.map((f, i) => <p key={i} className="text-[11px] text-amber-800">{f}</p>)}
      </CardContent>
    </Card>
  );
}
